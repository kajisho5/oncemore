"""The Python side of the Rust parity test: `python tests/rust_parity_cli.py
CASES.json` runs each case (a function of oncemore's ported modules and
its arguments) and prints one line a case, {"ok": result} or {"raise":
class, "message": str(e)}, exactly as the Rust driver (`oncemore-core
parity CASES.json`, rust/src/main.rs) prints it. It calls oncemore's own
functions; nothing here works anything out."""

import contextlib
import copy
import hashlib
import dataclasses
import io
import json
import os
import posixpath
import random
import re
import shutil
import sys
import tempfile
import threading
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from oncemore import (author, chapterfile, encodepresets, errors, fontfaces, graph, layerbreak, lpcmfix,  # noqa: E402
                      namelist, navigation, navscript, presets, project, pulldown, request, schemalite, simulate,
                      slideshow, space, subtitles, templates, typeset, uops)

_FILES = {}


def _resolve(v):
    """A schema given as {"$file": path}: read once."""
    if isinstance(v, dict) and "$file" in v:
        path = v["$file"]
        if path not in _FILES:
            with open(path, encoding="utf-8") as f:
                _FILES[path] = json.load(f)
        return _FILES[path]
    return v


class _Rng:
    """random(n) in a test: numbers worked out from a seed, the same in Rust."""

    def __init__(self, seed):
        self.seed, self.rolls = seed, 0

    def randint(self, a, b):
        self.rolls += 1
        return a + (self.seed * self.rolls * 7919) % (b - a + 1)


def _script(text, env):
    stmts = navscript.parse(text)
    names = navscript.variables(stmts)
    regs = {v: f"g{i + 3}" for i, v in enumerate(names)}
    expanded = navscript.expand(stmts, regs, lambda a: f"<{a}>;")
    variables = dict(env.get("vars") or {})
    registers = dict(env.get("registers") or {})
    log = []

    def set_(name, value):
        registers[name] = value
        log.append(["set", name, value])

    e = {"vars": variables, "get": lambda name: registers.get(name, 0), "set": set_,
         "play": lambda a: log.append(["play", a]), "rng": _Rng(env.get("seed", 1))}
    if isinstance(env.get("params"), list):
        params = env["params"]
        e["param"] = lambda n: params[n] if n < len(params) else 0
    try:
        left = navscript.run(stmts, e)
        ran = {"left": left, "vars": variables, "registers": registers, "log": log}
    except Exception as ex:  # (as the Rust driver: the error is the result)
        ran = {"raise": type(ex).__name__, "message": str(ex)}
    return {"stmts": repr(stmts), "variables": names, "actions": navscript.actions(stmts),
            "expand": expanded, "run": ran}


def _coded(code, params):
    return errors.coded(errors.OncemoreError("m", code=code, params=params))


def _measure(name):
    if name == "wide2":
        return lambda s: sum(2 if typeset.wide(c) else 1 for c in s)
    return len


def _shown(buttons):
    return SimpleNamespace(buttons=[SimpleNamespace(start=b.get("start", 0.0), end=b.get("end"))
                                    for b in buttons])


def _title(t):
    clips = [SimpleNamespace(source=c.get("source"), duration=c.get("duration"),
                             still=c.get("still", False), start=c.get("start", 0.0))
             for c in t.get("clips") or []]
    return SimpleNamespace(source=t.get("source"), clips=clips)


# -- build_project: the seam for files, fonts and the slideshow cache --------------
#
# A case gives the facts a build would get from the computer, and both
# implementations take them from there (DECISIONS §398):
#   path        the project file ("/p/project.oncemore.json")
#   files/dirs  the paths (as _Builder.file makes them) that are a file / a folder
#   every_file  every path is a file
#   home        what "~" is
#   font        the menu font the labels are measured with: None (no font read:
#               the estimate of silencechapters._width) or a recorded one,
#               {"upem", "advances": {char: units}, "default", "kern": {pair: units},
#               "extent": [ascender, descender], "line_height"}
#   check_files, slots, fmt   build_project's own arguments
#   float_sum   "neumaier" (Python 3.12 and later: sum() of floats is
#               compensated) or "plain" (3.11): the Python that made the cases
# The slideshow's file in the cache (a hash of its pictures' sizes and times
# and of slideshow.py's code) is the host's: here "slideshow:" and what it is of.


class _Path:
    """os.path with the case's files and home."""

    def __init__(self, facts):
        self.files, self.dirs = set(facts.get("files", [])), set(facts.get("dirs", []))
        self.home = facts.get("home", "/home/u")
        self.every = facts.get("every_file", False)

    def __getattr__(self, name):
        return getattr(posixpath, name)

    def isfile(self, p):
        return self.every or p in self.files

    def exists(self, p):
        return self.every or p in self.files or p in self.dirs

    def expanduser(self, p):
        if p.startswith("~") and (len(p) == 1 or p[1] == "/"):
            return (self.home.rstrip("/") + p[1:]) or "/"
        return p


class _Font(fontfaces.Font):
    """A recorded font: its advances, kerning and line metrics, measured by
    fontfaces.Font's own offsets() and cut_widths()."""

    def __init__(self, spec):
        self.spec, self.upem = spec, spec.get("upem", 1000)

    def glyph(self, ch):
        return ch

    def advance(self, glyph):
        return self.spec["advances"].get(glyph, self.spec.get("default", 600))

    def kern(self, a, b):
        return self.spec.get("kern", {}).get(a + b, 0)

    def extent(self):
        return tuple(self.spec.get("extent", (1.0, 0.3)))

    def line_height(self):
        return self.spec.get("line_height", 1.3)


def _dump(v):
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        return {f.name: _dump(getattr(v, f.name)) for f in dataclasses.fields(v)}
    if isinstance(v, (list, tuple)):
        return [_dump(x) for x in v]
    if isinstance(v, set):
        return sorted(_dump(x) for x in v)
    if isinstance(v, dict):
        return {k: _dump(x) for k, x in v.items()}
    return v


def _try(f):
    try:
        return {"ok": f()}
    except Exception as e:
        return {"raise": type(e).__name__, "message": str(e)}


def _derived(p):
    """What the build reads off the model: its properties and the registers."""
    d = p.disc
    out = {
        "disc": {"width": d.width, "height": d.height, "fps": list(d.fps), "dar": _try(lambda: d.dar),
                 "capacity": _try(lambda: d.capacity)},
        "titles": [{"track_bps": t.track_bps, "audio_bps": t.audio_bps,
                    "fps": list(project.title_fps(t, d)),
                    "points": _try(lambda t=t: [list(x) for x in project.chapter_points(
                        t.chapters, project.title_fps(t, d))])} for t in p.titles],
        "titleset_count": _try(lambda: p.titleset_count),
        "titlesets": [[t.id for t in p.titleset_titles(n)] for n in range(1, 4)],
        "uses_playlists": p.uses_playlists, "uses_remote_menu": p.uses_remote_menu,
        "uses_playall": p.uses_playall, "uses_resume": p.uses_resume,
        "uses_last_menu": p.uses_last_menu, "overrides": p.overrides,
        "link_transitions": _dump(p.link_transitions),
        "link_effects": [[m.id, b.id] for m, b in p.link_effects],
        "actions": p.actions(), "actions_as_written": p.actions(scripts=False),
        "entry_buttons": _dump(p.entry_buttons), "audio_langs": p.audio_langs,
        "subtitle_langs": p.subtitle_langs, "forced_streams": _dump(p.forced_streams),
        "root_menu": p.root_menu.id if p.root_menu else None,
        "button_regs": [author.button_reg(m) for m in p.menus],
        "resume_reg": author.resume_reg(p), "override_reg": author.override_reg(p),
        "last_menu_reg": author.last_menu_reg(p), "entry_reg": author.entry_reg(p),
        "script_registers": _try(lambda: author.script_registers(p)),
        "end_chapters": _dump(author.end_chapters(p)),
        "playlist_states": [[s, pl.id, i, it.title_id] for s, pl, i, it in author.playlist_states(p)],
    }
    return out


@contextlib.contextmanager
def _facts(facts):
    """build_project sees the case's files, home, font and slideshow path."""
    path = _Path(facts)
    font = _Font(facts["font"]) if facts.get("font") else None
    saved = (project.os, project._label_font, slideshow.output_path)
    project.os = SimpleNamespace(path=path, sep="/")
    project._label_font = lambda disc: font
    slideshow.output_path = lambda base, show, disc: (
        f"slideshow:{base}:{len(show.slides)}:{disc.standard}:{disc.aspect}")
    try:
        yield
    finally:
        project.os, project._label_font, slideshow.output_path = saved


def _project(data, facts):
    """build_project with the case's facts: the project, or {"error", ...}
    when it has problems."""
    data = copy.deepcopy(_resolve(data))
    try:
        with _facts(facts):
            return project.build_project(data, facts.get("path", "/p/project.oncemore.json"),
                                         check_files=facts.get("check_files", True),
                                         slots=facts.get("slots", False), fmt=facts.get("fmt"))
    except errors.ProjectError as e:
        return {"error": str(e), **errors.coded(e), "issues": e.issues}


def _build(data, facts):
    p = _project(data, facts)
    if isinstance(p, dict):
        return p
    model = _dump(p)
    model["scripts"] = {k: repr(v) for k, v in p.scripts.items()}
    return {"project": model, "derived": _derived(p)}


def _on_built(f):
    """A function of a built project: the case is (data, facts, *args); a
    project with problems gives its error as _build does."""
    def run(data, facts, *args):
        p = _project(data, facts)
        return p if isinstance(p, dict) else f(p, facts, *args)
    return run


def _py311(facts):
    return facts.get("float_sum") == "plain"


class _Files:
    """build_xml's files: named from the menus', titles' and videos' own names."""

    def __init__(self, p):
        self.menus = {m.id: (f"/w/{m.id}-intro.mpg", f"/w/{m.id}-loop.mpg") if m.buttons_at_loop
                      else f"/w/{m.id}.mpg" for m in p.menus}
        self.titles = {t.id: f"/w/{t.id}.mpg" for t in p.titles}
        self.transitions = {k[0]: f"{k[0]}.mpg" for k in p.link_transitions}


def _author(p, facts):
    """build_xml, and what each of the disc's actions is as a command in the
    menus, at a title's end in each titleset and as a button over the first title."""
    f = _Files(p)
    out = {"xml": _try(lambda: author.build_xml(p, f.menus, f.titles, "/out/DVD", f.transitions))}
    sets = _try(lambda: p.titleset_count)
    out["actions"] = [[a, _try(lambda: author._menu_domain_command(p, a)),
                       _try(lambda: author.button_command(p, a)),
                       [_try(lambda ts=ts: author._end_command(p, a, ts))
                        for ts in range(1, min(sets.get("ok", 1), 3) + 1)],
                       _try(lambda: author.title_button_command(p, p.titles[0], a)),
                       _try(lambda: author.end_command(p, a, None))]
                      for a in dict.fromkeys(p.actions() + p.actions(scripts=False))]
    return out


def _graph(p, facts):
    g = graph.build(p)
    return {"build": g, "reachable": sorted(graph.reachable(g)), "check": graph.check(p, codes=True),
            "plain": graph.check(p)}


class _Sim(simulate.Simulator):
    """The simulator, with the harness's guard against a key that never
    ends (the "end" key on a title whose end plays it again loops forever):
    10000 chapters a key at most, then RuntimeError."""
    budget = 0

    def play_chapter(self, s, t):
        self.budget -= 1
        if self.budget < 0:
            raise RuntimeError("the simulator does not stop (more than 10000 chapters on one key)")
        return super().play_chapter(s, t)


def _simulate(p, facts, keys, seed=1, player=None):
    """The disc started and the keys pressed: the state after each (or the
    error and the state it left), and what a viewer sees then. Scripts'
    random(n) come from random seeded with `seed`."""
    random.seed(seed)
    sim = _Sim(p)
    try:
        s = sim.start()
    except Exception as e:
        return {"start": {"raise": type(e).__name__, "message": str(e)}}
    out = {"start": {"ok": json.loads(json.dumps(s))}, "steps": []}
    if player is not None:
        s["player"] = player
    for k in keys:
        sim.budget = 10000
        try:
            sim.press(s, k)
            step = {"ok": json.loads(json.dumps(s))}
        except Exception as e:
            step = {"raise": type(e).__name__, "message": str(e), "state": json.loads(json.dumps(s))}
        step["view"] = _try(lambda: list(sim.view(s)))
        out["steps"].append(step)
    return out


def _fix_file(src, out, chunk):
    """lpcmfix.fix_file on a copy of `src` at `out` ({impl} named "py"; the
    Rust driver's is "rs"), which the test then compares byte for byte."""
    out = out.replace("{impl}", "py")
    if src is not None:
        shutil.copyfile(src, out)
    return lpcmfix.fix_file(out, chunk)


def _loads(text, minor=None):
    """json.loads: the value, or the JSONDecodeError's message and position."""
    try:
        return {"value": json.loads(text)}
    except json.JSONDecodeError as e:
        return {"decode": [e.msg, e.pos, e.lineno, e.colno]}


MTIME_NS = 1_700_000_000_123_456_789


def _write(folder, files):
    """The case's files written in its own folder (text as UTF-8, {"hex":
    ...} as those bytes, {"folder": true} a folder in its place, null: not
    there), each with the same modification time."""
    os.makedirs(folder, exist_ok=True)
    for name, text in files.items():
        full = os.path.join(folder, name)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        if os.path.isdir(full) and text != {"folder": True}:
            shutil.rmtree(full)
        if text is None:
            if os.path.exists(full):
                os.remove(full)
            continue
        if text == {"folder": True}:
            if os.path.exists(full) and not os.path.isdir(full):
                os.remove(full)
            os.makedirs(full, exist_ok=True)
            continue
        with open(full, "wb") as f:
            f.write(bytes.fromhex(text["hex"]) if isinstance(text, dict) else text.encode("utf-8"))
        os.utime(full, ns=(MTIME_NS, MTIME_NS))


def _refused(e):
    return {"class": type(e).__name__, "error": str(e), "issues": getattr(e, "issues", [])}


def _request(folder, files, name, facts, givens, minor=None):
    """A request file read (as read_request reads it), the project it makes,
    its token and its chapters, and confirmed() with each of `givens` (the
    request's own token for "{token}"); the projects built with the case's
    facts."""
    _write(folder, files)
    try:
        req, path = request.read_request(os.path.join(folder, name))
    except errors.OncemoreError as e:
        return {"read": _refused(e)}
    tok = request.token(req, path)
    out = {"read": req, "path": path, "project": request.to_project(req), "token": tok,
           "chapters": request.expected_chapters(req), "confirmed": []}
    facts = dict(facts, path=path)
    for given in givens:
        given = tok if given == "{token}" else given
        try:
            with _facts(facts):
                _, p = request.confirmed(path, given)
            out["confirmed"].append({"titles": [t.id for t in p.titles], "menus": [m.id for m in p.menus],
                                     "warnings": list(p.warnings)})
        except errors.OncemoreError as e:
            out["confirmed"].append(_refused(e))
    return out


def _patched_file(f):
    """f on a copy of `src` at `out` ({impl} named "py"): its result or
    error, and the SHA-256 of the file it leaves (unless `digest` is false:
    the benchmark compares the files itself)."""
    def run(src, out, digest=True):
        template, out = out, out.replace("{impl}", "py")
        shutil.copyfile(src, out)
        result = _try(lambda: f(out))
        if "message" in result:                 # (the copy's path, as it was given)
            result["message"] = result["message"].replace(out, template)
        if digest:
            with open(out, "rb") as fh:
                result["sha256"] = hashlib.sha256(fh.read()).hexdigest()
        return result
    return run


def _soft_pulldown(data):
    b = bytearray.fromhex(data)
    return [pulldown.soft_pulldown(b), b.hex()]


def _preset_new(folder, pid, label, standard, aspect, force, existing):
    """presets.new in `folder` ({impl} named "py"; an `existing` project file
    there first): its result or error with the folder written "{folder}",
    and the project file it leaves."""
    real = folder.replace("{impl}", "py")
    shutil.rmtree(real, ignore_errors=True)
    if existing is not None:
        os.makedirs(real)
        with open(os.path.join(real, "project.oncemore.json"), "w", encoding="utf-8") as f:
            f.write(existing)
    out = _try(lambda: presets.new(pid, real, label, standard, aspect, force))
    try:
        with open(os.path.join(real, "project.oncemore.json"), encoding="utf-8") as f:
            out["file"] = f.read()
    except FileNotFoundError:
        out["file"] = None
    out["media"] = os.path.isdir(os.path.join(real, "media"))
    return json.loads(json.dumps(out).replace(real, "{folder}"))


def _chapters(text, fmt, fps):
    """A chapter file's text read (parse), and what is read written in each
    form and as a title's chapter entries at `fps`."""
    out = {"detect": chapterfile.detect(text), "parse": _try(lambda: list(chapterfile.parse(text, fmt)))}
    if "ok" in out["parse"]:
        chapters = out["parse"]["ok"][0]
        out["write"] = [_try(lambda f=f: chapterfile.write(chapters, f)) for f in chapterfile.FORMATS + ("srt",)]
        out["entries"] = _try(lambda: chapterfile.entries(chapters, tuple(fps)))
    return out


def _layers(ifos, total, want, shift_ok):
    """The chapters of IFO files (given as hex) and the layer break picked
    from them."""
    ifos = {k: bytes.fromhex(v) for k, v in ifos.items()}
    out = {"cells": {k: _try(lambda v=v: [list(c) for c in layerbreak.chapter_cells(v)])
                     for k, v in ifos.items() if k != "VIDEO_TS.IFO"},
           "bases": _try(lambda: [list(x) for x in layerbreak.vts_bases(ifos).items()]),
           "chapters": _try(lambda: [list(c) for c in layerbreak.chapters(ifos)])}
    if "ok" in out["chapters"]:
        found = [tuple(c) for c in out["chapters"]["ok"]]
        out["pick"] = _try(lambda: list(layerbreak.pick(found, total, want, shift_ok)))
        out["problems"] = [layerbreak.problem(c[3], total) for c in found]
    out["needed"] = layerbreak.needed(total)
    return out


def _space(needs, disks):
    """space.check on made-up disks: `disks` gives the folders that are
    there, each with its device and free bytes (null: os.stat or
    disk_usage fails)."""
    dirs = {d for d in disks}

    def stat(p):
        if disks.get(p, {}).get("dev") is None:
            raise OSError(2, "No such file or directory")
        return SimpleNamespace(st_dev=disks[p]["dev"])

    def usage(p):
        if disks.get(p, {}).get("free") is None:
            raise OSError(2, "No such file or directory")
        return SimpleNamespace(free=disks[p]["free"])

    warned = []
    saved = space.os, space.shutil
    space.os = SimpleNamespace(stat=stat, sep="/", path=SimpleNamespace(abspath=posixpath.abspath, dirname=posixpath.dirname,
                                                                        isdir=lambda p: p in dirs))
    space.shutil = SimpleNamespace(disk_usage=usage)
    try:
        out = _try(lambda: space.check([tuple(n) for n in needs], SimpleNamespace(warn=warned.append)))
    finally:
        space.os, space.shutil = saved
    out["warnings"] = warned
    return out


# -- step 4 (DECISIONS §402) ---------------------------------------------------

def _tree(e):
    return [e.tag, dict(e.attrib), e.text, e.tail, [_tree(c) for c in e]]


def _fromstring(text, is_bytes):
    import xml.etree.ElementTree as ElementTree
    try:
        return _tree(ElementTree.fromstring(bytes.fromhex(text) if is_bytes else text))
    except ElementTree.ParseError as e:
        return {"error": str(e)}


def _decompressobj(data, max_length):
    import zlib
    return zlib.decompressobj().decompress(bytes.fromhex(data), max_length).hex()


def _oncemore(f):
    """f's result, or the OncemoreError it raises: class, message, hint
    (any other exception is the driver's {"raise": ...} line)."""
    def run(*args):
        try:
            return {"ok": f(*args)}
        except errors.OncemoreError as e:
            return {"class": type(e).__name__, "message": str(e), "hint": e.hint}
    return run


def _template(out):
    out = out.replace("{impl}", "py")
    namelist.write_template(out)
    with open(out, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _env(env):
    """os.environ for a while: each key set, or taken away (None)."""
    @contextlib.contextmanager
    def patched():
        old = {k: os.environ.get(k) for k in env}
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        try:
            yield
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    return patched()


def _library_path(env):
    with _env(env):
        return encodepresets.library()


def _library(folder, files, ops, minor=None):
    """The encode-preset library in `folder` ({impl} named "py"), its files
    written first (hex; null: a folder), then each op run in turn
    (list, save, get, import, delete): each one's result or error, and the
    files left (hex)."""
    folder = folder.replace("{impl}", "py")
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    for name, data in files.items():
        path = os.path.join(folder, name)
        if data is None:
            os.makedirs(path)
        else:
            with open(path, "wb") as f:
                f.write(bytes.fromhex(data))
    out = []
    with _env({"ONCEMORE_ENCODE_PRESETS": folder}):
        for op, *args in ops:
            f = {"list": encodepresets.list_presets, "save": encodepresets.save, "get": encodepresets.get,
                 "import": encodepresets.import_text, "delete": encodepresets.delete}[op]
            out.append(_try(lambda: f(*args)))
    left = {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            with open(path, "rb") as f:
                left[name] = f.read().hex()
        else:
            left[name] = None
    return json.loads(json.dumps({"ops": out, "files": left}).replace(json.dumps(folder)[1:-1], "{folder}"))


def _load(path, facts, minor=None):
    """load_project as the command reads a project: the path resolved and
    the file read for real ({impl} named "py"), then built with the case's
    facts; the folder named "{folder}" in what comes out."""
    path = path.replace("{impl}", "py")
    resolved = project.resolve_project_path(path)
    try:
        data = project.read_json(resolved)
    except errors.ProjectError as e:
        out = {"error": str(e), **errors.coded(e), "issues": e.issues}
    else:
        out = _build(data, dict(facts, path=resolved))
    folder = os.path.dirname(path)
    return json.loads(json.dumps(out).replace(json.dumps(folder)[1:-1], "{folder}"))


def _iso(path):
    out = {"files": _try(lambda: {n: list(v) for n, v in layerbreak.iso_video_ts(path).items()})}
    out["chapters"] = _try(lambda: [[list(c) for c in x] if isinstance(x, list) else x
                                    for x in layerbreak.iso_chapters(path)])
    return out


def _read_folder(path):
    return sorted([n, hashlib.sha256(b).hexdigest()] for n, b in layerbreak.read_folder(path).items())


def _png_draw(w, h, fill, ops, palette, depth, gets, minor=None):
    from oncemore import png4
    c = png4.Canvas(w, h, fill)
    steps = []
    for op in ops:
        if op[0] == "fill":
            steps.append(_try(lambda: c.fill_rect(*op[1:])))
        elif op[0] == "stroke":
            steps.append(_try(lambda: c.stroke_rect(*op[1:])))
        else:
            steps.append(_try(lambda: c.blit_mask(png4.Mask.from_gray(bytes.fromhex(op[1]), *op[2:5]), op[5])))
    return {"steps": steps, "pixels": bytes(c.pixels).hex(), "used": c.used_indices(),
            "get": [_try(lambda: c.get(gets[i], gets[i + 1])) for i in range(0, len(gets), 2)],
            "png": _try(lambda: png4.encode_indexed_png(c, palette, depth).hex())}


def _png_read(data):
    from oncemore import png4
    c, palette = png4.read_indexed_png(bytes.fromhex(data))
    return {"size": [c.width, c.height], "pixels": bytes(c.pixels).hex(), "palette": [list(p) for p in palette]}


def _png_mask(data, w, h, threshold):
    from oncemore import png4
    m = png4.Mask.from_gray(bytes.fromhex(data), w, h, threshold)
    return {"runs": [list(r) for r in m.runs], "bbox": list(m.bbox()) if m.bbox() else None}


def _coverage(path, probes):
    from oncemore import fontcheck
    cov = fontcheck.coverage(path)
    return {"count": len(cov.ranges), "ranges": [list(r) for r in cov.ranges[:200]],
            "in": [p in cov for p in probes]}


# -- step 5 (DECISIONS §406): fontfaces, psd, splitdisc -------------------------------

def _digest(b):
    return [len(b), hashlib.sha256(bytes(b)).hexdigest()]


def _font(path, probes):
    fontfaces.font.cache_clear()
    f = fontfaces.Font(path)
    texts = probes.get("texts", [])
    return {"family": f.family, "subfamily": f.subfamily, "weight": f.weight, "italic": f.italic,
            "bold": f.bold, "upem": f.upem,
            "glyphs": [_try(lambda c=c: f.glyph(c)) for c in probes.get("chars", "")],
            "advances": [_try(lambda g=g: f.advance(g)) for g in probes.get("glyphs", [])],
            "kerns": [_try(lambda p=p: f.kern(p[0], p[1])) for p in probes.get("pairs", [])],
            "extent": _try(lambda: list(f.extent())),
            "line_height": _try(f.line_height),
            "offsets": [_try(lambda t=t: list(f.offsets(t[0], t[1], t[2], t[3]))) for t in texts],
            "cut_widths": [_try(lambda t=t: f.cut_widths(t[0], t[1], t[4], t[2], t[3])) for t in texts]}


class _Fc:
    """fc-list as the case gives it: not installed (None), its output, or
    a run that fails; the families asked for are kept."""

    def __init__(self, spec):
        self.spec, self.asked = spec, []

    def which(self, name):
        return None if self.spec is None else "/usr/bin/fc-list"

    def run(self, cmd, **kw):
        self.asked.append(cmd[1:])
        if "error" in self.spec:
            raise OSError("fc-list failed")
        return SimpleNamespace(stdout=self.spec["out"])


def _faces(path, fc, bold, italic):
    import subprocess
    spec = _Fc(fc)
    saved = fontfaces.shutil, fontfaces.subprocess
    fontfaces.shutil = SimpleNamespace(which=spec.which)
    fontfaces.subprocess = SimpleNamespace(run=spec.run, SubprocessError=subprocess.SubprocessError)
    try:
        fontfaces.font.cache_clear()
        fontfaces.faces.cache_clear()
        found = _try(lambda: [[b, i, p] for (b, i), p in fontfaces.faces(path).items()])
        asked = list(spec.asked)
        fontfaces.font.cache_clear()
        fontfaces.faces.cache_clear()
        one = _try(lambda: fontfaces.face(path, bold, italic))
        return {"faces": found, "asked": asked, "face": one, "asked2": spec.asked[len(asked):]}
    finally:
        fontfaces.shutil, fontfaces.subprocess = saved


def _psd(source, names, png):
    from oncemore import psd
    try:
        doc = psd.read_psd(bytes.fromhex(source["hex"]) if "hex" in source else source["path"])
    except psd.PsdError as e:
        return {"class": "PsdError", "message": str(e), "hint": e.hint}

    def layer(lr):
        m = lr.mask
        return {"index": lr.index, "name": lr.name, "kind": lr.kind, "visible": lr.visible,
                "opacity": lr.opacity, "fill_opacity": lr.fill_opacity, "blend_mode": lr.blend_mode,
                "clipping": lr.clipping, "flags": lr.flags, "bounds": list(lr.bounds),
                "size": [lr.width, lr.height], "empty": lr.is_empty, "group": lr.is_group,
                "folder": lr.folder, "folder_open": lr.folder_open, "layer_id": lr.layer_id,
                "effective_visible": lr.effective_visible, "path": list(lr.path),
                "children": [c.index for c in lr.children],
                "parent": lr.parent.index if lr.parent is not None else None,
                "walk": [c.index for c in lr.walk()],
                "info": [[k.hex(), _digest(v)] for k, v in lr.info.items()],
                "channels": [[cid, comp, len(data)] for cid, (comp, data) in lr._channels.items()],
                "mask": None if m is None else {
                    "bounds": list(m.bounds), "size": [m.width, m.height], "default": m.default_color,
                    "flags": m.flags, "relative": m.relative, "disabled": m.disabled,
                    "data": _try(lambda: None if m.data() is None else _digest(m.data()))},
                "rgba": _try(lambda: _digest(lr.rgba()))}

    composite = _try(doc.composite)
    png_out = None
    if png and composite.get("ok") is not None:
        png_out = _try(lambda: _digest(psd.png_bytes(doc.width, doc.height, composite["ok"])))
    if "ok" in composite and composite["ok"] is not None:
        composite = {"ok": _digest(composite["ok"])}
    return {"version": doc.version, "width": doc.width, "height": doc.height, "depth": doc.depth,
            "channels": doc.channels, "color_mode": doc.color_mode, "color_mode_name": doc.color_mode_name,
            "is_psb": doc.is_psb, "merged_alpha_flag": doc.merged_alpha_flag,
            "resources": [[k, _digest(v)] for k, v in doc.resources.items()],
            "global_info": [[k.hex(), _digest(v)] for k, v in doc.global_info.items()],
            "merged": None if doc._merged is None else [doc._merged[0], len(doc._merged[1])],
            "layers": [lr.index for lr in doc.layers], "walk": [lr.index for lr in doc.walk()],
            "records": [layer(lr) for lr in doc.records],
            "guides": _try(lambda: [list(g) for g in doc.guides()]),
            "transparency": _try(doc.has_transparency),
            "composite": composite, "png": png_out,
            "find": [(lambda f: None if f is None else f.index)(doc.find(n)) for n in names]}


def _split_refused(e):
    return {"class": type(e).__name__, "message": str(e), "code": e.code, "params": e.params,
            "hint": e.hint, "issues": getattr(e, "issues", None)}


def _split_plan(data, seconds, generated, spec, texts, defaults, float_sum=None):
    from oncemore import splitdisc
    calls = []

    def fits(half, side):
        calls.append([side, [t["id"] for t in half["titles"]]])
        total = 0.0
        for t in half["titles"]:
            a = project.parse_time(t.get("in", 0))
            b = project.parse_time(t["out"]) if "out" in t else seconds.get(t["id"], 0.0)
            total += b - a
        if any(t["id"] in spec.get("bad", []) for t in half["titles"]):
            splitdisc.refuse("invalid", f"disc {side} would not pass the project check (x)", side=side,
                             detail="x")
        return total <= spec.get("cap", 0.0)

    try:
        cut, halves, notes = splitdisc.plan(data, seconds, generated, fits, texts=texts, defaults=defaults)
        out = {"cut": list(cut), "halves": halves, "notes": notes}
    except errors.OncemoreError as e:
        out = _split_refused(e)
    return {"plan": out, "calls": calls}


def _inspect_stub(spec):
    """build.inspect as the case makes it up (the same in the Rust driver)."""
    def inspect(p, reporter=None, prepare=False, capacity=None):
        durations = spec.get("durations", {})
        infos, total = {}, 0.0
        for t in p.titles:
            if t.id in spec.get("broken", []):
                raise errors.ProjectError("a title is broken",
                                          [errors.issue(f"titles.{t.id}", "it is broken")],
                                          code="project_invalid")
            whole = float(durations.get(t.id, 60.0))
            if t.clips:
                d = 0.0
                for c in t.clips:
                    d += c.hold if c.hold is not None else (c.end if c.end is not None else whole) - c.start
            else:
                d = whole
            infos[t.id] = {"duration": d}
            total += d
        rate, cap = spec.get("rate", 0), spec.get("capacity", 0)
        est = int(total * rate)
        if capacity is None and est > cap:
            raise errors.ProjectError(f"{est} bytes do not fit in {cap}", code="not_fit")
        warn = {"t1": {"code": "low_rate"}} if est > cap * 0.8 else {}
        return infos, {"total_seconds": total, "estimated_bytes": est, "capacity": cap,
                       "video_bps": rate * 8, "warning_codes": warn}
    return inspect


def _write_tree(root, files):
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    for rel, data in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if isinstance(data, str):
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(data)
        else:
            os.makedirs(p, exist_ok=True)


@contextlib.contextmanager
def _real_files():
    """The computer's own files; no menu font, the slideshow's file named
    as the Rust driver names it."""
    saved = (project._label_font, slideshow.output_path)
    project._label_font = lambda disc: None
    slideshow.output_path = lambda base, show, disc: (
        f"slideshow:{base}:{len(show.slides)}:{disc.standard}:{disc.aspect}")
    try:
        yield
    finally:
        project._label_font, slideshow.output_path = saved


def _split_paths(data, rel, root, files):
    from oncemore import splitdisc
    root = root.replace("{impl}", "py")
    _write_tree(root, files)
    with _real_files():
        return sorted(splitdisc._paths(copy.deepcopy(data), os.path.join(root, rel)))


def _split(root, files, rel, into, texts, force, spec, minor=None):
    from oncemore import build as buildmod
    from oncemore import splitdisc
    root = root.replace("{impl}", "py")
    _write_tree(root, files)
    saved = buildmod.inspect
    buildmod.inspect = _inspect_stub(spec)
    try:
        with _real_files():
            try:
                result = {"ok": splitdisc.split(os.path.join(root, rel),
                                                os.path.join(root, into) if into is not None else None,
                                                texts=texts, force=force)}
            except errors.OncemoreError as e:
                result = {"ok": _split_refused(e)}
            except Exception as e:
                result = {"raise": type(e).__name__, "message": str(e)}
    finally:
        buildmod.inspect = saved
    written = {}
    paths = []
    for dirpath, dirs, names in os.walk(root):
        for n in names:
            if n == project.PROJECT_FILENAME:
                paths.append(os.path.relpath(os.path.join(dirpath, n), root))
    for rel_ in sorted(paths, key=lambda r: r.split("/")):
        with open(os.path.join(root, rel_), encoding="utf-8") as f:
            written[rel_] = f.read()
    done = {"result": result, "written": written}
    return json.loads(json.dumps(done).replace(json.dumps(root)[1:-1], "{folder}"))


FUNCTIONS = {
    "fontfaces.font": _font,
    "fontfaces.faces": _faces,
    "psd.read": _psd,
    "psd.png_bytes": lambda w, h, data: _digest(__import__("oncemore.psd", fromlist=["x"]).png_bytes(
        w, h, bytes.fromhex(data))),
    "splitdisc.cuts": lambda data, seconds, float_sum=None: [list(c) for c in __import__(
        "oncemore.splitdisc", fromlist=["x"]).cuts(data, seconds)],
    "splitdisc.plan": _split_plan,
    "splitdisc.rebase": lambda data, paths, old, new: __import__("oncemore.splitdisc", fromlist=["x"]).rebase(
        data, set(paths), old, new),
    "splitdisc.paths": _split_paths,
    "splitdisc.split": _split,
    "fontcheck.missing": lambda path, text: __import__("oncemore.fontcheck", fromlist=["x"]).missing(path, text),
    "fontcheck.coverage": _coverage,
    "png4.draw": _png_draw,
    "png4.read": _png_read,
    "png4.mask": _png_mask,
    "png4.parse_color": lambda v: list(__import__("oncemore.png4", fromlist=["x"]).parse_color(v)),
    "layerbreak.iso": _iso,
    "layerbreak.read_folder": _read_folder,
    "request.dvd_chapters": request.dvd_chapters,
    "project.load": _load,
    "project.resolve_path": project.resolve_project_path,
    "encodepresets.library_path": _library_path,
    "encodepresets.library": _library,
    "zlib.compress": lambda data, level: __import__("zlib").compress(bytes.fromhex(data), level).hex(),
    "zlib.decompress": lambda data: __import__("zlib").decompress(bytes.fromhex(data)).hex(),
    "zlib.decompressobj": _decompressobj,
    "zlib.crc32": lambda data: __import__("zlib").crc32(bytes.fromhex(data)),
    "xml.fromstring": _fromstring,
    "namelist.read": _oncemore(namelist.read),
    "namelist.sheet_name": namelist.sheet_name,
    "namelist.heading": namelist._heading,
    "namelist.letters": namelist._letters,
    "namelist.write_template": _template,
    "space.check": _space,
    "space.gb": space.gb,
    "layerbreak.read": _layers,
    "chapterfile.read": _chapters,
    "chapterfile.decode": lambda raw: chapterfile.decode(bytes.fromhex(raw)),
    "chapterfile.keep_frame": lambda t, fps: chapterfile.keep_frame(t, tuple(fps)),
    "chapterfile.clock": chapterfile.clock,
    "presets.list": presets.list_presets,
    "presets.project": presets.project,
    "presets.new": _preset_new,
    "encodepresets.settings_of": encodepresets.settings_of,
    "encodepresets.check": encodepresets.check,
    "encodepresets.document": encodepresets.document,
    "templates.make_menu": lambda template, data, menu_id, back, float_sum=None: templates.make_menu(
        template, data, menu_id, back),
    "pulldown.soft_pulldown": _soft_pulldown,
    "pulldown.patch_file": _patched_file(pulldown.patch_file),
    "pulldown.progressive": _patched_file(pulldown.progressive_program_stream),
    "json.loads": _loads,
    "request.request": _request,
    "errors.issue": lambda path, message, code, params: errors.issue(path, message, code, **params),
    "errors.coded": _coded,
    "errors.exit_code": lambda name: getattr(errors, name).exit_code,
    "uops.dvd_mask": uops.dvd_mask,
    "uops.bd_mask": uops.bd_mask,
    "navigation.compute": lambda buttons: navigation.compute([(b[0], tuple(b[1]), b[2]) for b in buttons]),
    "schemalite.validate": lambda instance, schema: [list(e) for e in
                                                     schemalite.validate(instance, _resolve(schema))],
    "navscript.script": _script,
    "project.parse_time": project.parse_time,
    "project.format_time": project.format_time,
    "project.gop_limits": lambda fps: list(project.gop_limits(fps)),
    "project.keyframe_plan": project.keyframe_plan,
    "project.frame_at": project.frame_at,
    "project.thumb_time": project.thumb_time,
    "project.chapter_points": lambda chapters, fps: list(project.chapter_points(chapters, fps)),
    "project.parse_bitrate": project.parse_bitrate,
    "project.parse_action": lambda s: list(project.parse_action(s)),
    "project.page_id": project.page_id,
    "project.limits": lambda fmt: [project.title_limit(fmt), project.chapter_limit(fmt),
                                   project.audio_track_limit(fmt), project.angle_limit(fmt)],
    "project.input_limits": lambda schema: project.input_limits(_resolve(schema)),
    "project.clip_starts": lambda durations: project.clip_starts(
        SimpleNamespace(clips=[SimpleNamespace(duration=d) for d in durations])),
    "project.source_at": lambda title, time: list(project.source_at(_title(title), time)),
    "project.button_times": lambda buttons: project.button_times(_shown(buttons)),
    "project.button_stretches": lambda buttons: [list(s) for s in project.button_stretches(_shown(buttons))],
    "project.one_line": project.one_line,
    "project.picture_label": project._picture_label,
    "project.safe_margin": project.safe_margin,
    "project.nav_row": project.nav_row,
    "project.heading_y": project.heading_y,
    "project.chapter_grid": lambda kw: project.chapter_grid(**kw),
    "project.build": _build,
    "author.commands": _on_built(_author),
    "simulate.run": _on_built(_simulate),
    "graph.build": _on_built(_graph),
    "project.label_format": project._chapter_label,
    "project.page_format_ok": project._page_format_ok,
    "project.normalize_label": project.normalize_label,
    "project.disc_name": project.disc_name,
    "project.whole": project.whole,
    "subtitles.timecode_seconds": subtitles.timecode_seconds,
    "lpcmfix.fix_file": _fix_file,
    "typeset.wrap": lambda text, measure, width: typeset.wrap(text, _measure(measure), width),
    "typeset.wide": typeset.wide,
}


# -- step 6 (DECISIONS §409) ------------------------------------------------------------
#
# The modules of step 6 that are mostly computation. Where they run a
# program (ffmpeg, ffprobe, an ISO tool) or call a vendored library's
# writer (udfkit, vtskit, bdmvkit), the case supplies the answer and the
# driver records what was asked: the Rust driver does the same.

def _oerr(e):
    return {"class": type(e).__name__, "message": str(e), "hint": e.hint, "code": e.code,
            "params": e.params, "details": e.details, "issues": getattr(e, "issues", None)}


def _caught(f):
    """{"ok": f()}, an OncemoreError as {"error": ...}, or {"raise", "message"}."""
    try:
        return {"ok": f()}
    except errors.OncemoreError as e:
        return {"error": _oerr(e)}
    except Exception as e:
        return {"raise": type(e).__name__, "message": str(e)}


def _pid_free(v, root=None):
    """The record with the process's own names taken out: the folder of the
    case as {folder}, the process and thread ids as {pid}."""
    text = json.dumps(v)
    if root:
        text = text.replace(json.dumps(root)[1:-1], "{folder}")
    text = text.replace(f"{os.getpid()}-{threading.get_ident()}", "{pid}").replace(f".{os.getpid()}.", ".{pid}.")
    return json.loads(text)


def _write_files(root, files):
    """A folder of the case: text (str), an empty file of a size ({"size"}:
    sparse), or a folder (None)."""
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    for rel, data in files.items():
        p = os.path.join(root, rel)
        if data is None:
            os.makedirs(p, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            if isinstance(data, dict):
                f.truncate(data["size"])
            else:
                f.write(data.encode("utf-8"))
        os.utime(p, ns=(MTIME_NS, MTIME_NS))


def _listing(root):
    """Every file (its size) and folder under root, sorted."""
    out = []
    for dirpath, dirs, names in os.walk(root):
        for d in dirs:
            out.append([os.path.relpath(os.path.join(dirpath, d), root), None])
        for n in names:
            p = os.path.join(dirpath, n)
            out.append([os.path.relpath(p, root), os.path.getsize(p)])
    return sorted(out)


def _probe_of(answers, asked):
    """encode.probe as the case answers it: its dict, {} for a path it does
    not name, or ToolFailedError ("error")."""
    def probe(path):
        asked.append(path)
        a = answers.get(path) if isinstance(path, str) else None
        if a == "error":
            raise errors.ToolFailedError(f"cannot read {path}")
        return dict(a or {})
    return probe


# report

class _Err(io.StringIO):
    def __init__(self, tty):
        super().__init__()
        self.tty = tty

    def isatty(self):
        return self.tty


def _report(json_mode, verbose, tty, ops):
    from oncemore import report
    out, err = io.StringIO(), _Err(tty)
    r = report.Reporter(json_mode, verbose, out=out, err=err)
    clock = [0.0]
    saved = report.time
    report.time = SimpleNamespace(monotonic=lambda: clock[0])
    done = []
    try:
        for op in ops:
            name, args = op[0], list(op[1:])
            if name == "progress":
                clock[0] = args.pop(0)
            if name == "error":
                done.append(_caught(lambda: r.error(args[0], args[1], **args[2])))
            else:
                done.append(_caught(lambda: getattr(r, name)(*args)))
    finally:
        report.time = saved
    return {"done": done, "out": out.getvalue(), "err": err.getvalue()}


def _eta(ops):
    from oncemore import report
    e = report.Eta()
    seen = []
    for op in ops:
        if op[0] == "update":
            e.update(op[1], op[2])
            seen.append([e.start, e.value, e.at])
        else:
            seen.append(e.remaining(op[1]))
    return seen


# scenes

def _scenes_detect(path, threshold, min_gap, start, end, rc, stderr):
    from oncemore import scenes, tools
    ran = []

    class Proc:
        returncode = rc

        def communicate(self, timeout=None):
            return "", stderr

    def popen(cmd, **kw):
        ran.append(list(cmd))
        return Proc()

    saved = scenes.tools
    scenes.tools = SimpleNamespace(require=lambda names: None, find=lambda n: n, popen=popen,
                                   stop=lambda p, t: None, finished=lambda p: None, tail=tools.tail)
    try:
        result = _caught(lambda: scenes.detect(path, threshold, min_gap, start, end))
    finally:
        scenes.tools = saved
    return {"ran": ran, "result": result}


# avchd

def _avchd_lay_out(root, files, bdmv, out):
    from oncemore import avchd
    root = root.replace("{impl}", "py")
    _write_files(root, files)
    r = _caught(lambda: list(avchd.lay_out(os.path.join(root, bdmv), os.path.join(root, out))))
    return _pid_free({"result": r, "files": _listing(root)}, root)


# iso

def _iso_make(root, files, tool, writes, names, label, udf_name, shift, reporting):
    from oncemore import iso
    root = root.replace("{impl}", "py")
    _write_files(root, files)
    log = []

    def run(cmd, log=None, what=None):
        log_.append(["run", list(cmd), what, _listing(cmd[-1]) if os.path.isdir(cmd[-1]) else None])
        out = cmd[cmd.index("-o") + 1]
        if writes == "fail":
            raise errors.ToolFailedError(f"{what} failed")
        if writes:
            with open(out + ("" if writes == "plain" else "." + writes), "wb") as f:
                f.write(b"ISO")
    log_ = log

    def write_dvd(src, out, label, **kw):
        log.append(["write_dvd", src, out, label, kw.get("shift"), kw.get("udf_label"), kw.get("ecc"),
                    kw.get("on_progress") is not None])
        if kw.get("on_progress"):
            kw["on_progress"](0.5)
        if writes != "fail":
            with open(out, "wb") as f:
                f.write(b"UDF")

    class Rep:
        def warn(self, m):
            log.append(["warn", m])

        def progress(self, step, f):
            log.append(["progress", step, f])

    saved = (iso.tools, iso.discimage)
    iso.tools = SimpleNamespace(require=lambda names, **kw: log.append(["require", names, kw]),
                                iso_tool=lambda pref: tuple(tool), run=run)
    iso.discimage = SimpleNamespace(write_dvd=write_dvd, volume_names=lambda p: dict(names))
    try:
        r = _caught(lambda: iso.make_iso(os.path.join(root, "DVD"), os.path.join(root, "out", "disc.iso"),
                                         label, tool[0], reporter=Rep() if reporting else None, shift=shift,
                                         udf_name=udf_name))
    finally:
        iso.tools, iso.discimage = saved
    return _pid_free({"result": r, "log": log, "files": _listing(root)}, root)


def _iso_entries(root, files):
    from oncemore import iso
    root = root.replace("{impl}", "py")
    _write_files(root, files)
    d = os.path.join(root, "DVD")
    entries = _caught(lambda: iso._disc_entries(d))
    staged = _caught(lambda: list(iso._staging(d)))
    return _pid_free({"entries": entries, "staging": staged, "files": _listing(root)}, root)


# clips

def _clips_apply(p, facts, modes, answers, which):
    from oncemore import clips
    for t in p.titles:
        if t.id in modes:
            t.video_mode = modes[t.id]
    asked = []
    probe = _probe_of(answers, asked)
    saved = clips.os
    clips.os = SimpleNamespace(path=_Path(facts), stat=os.stat)
    try:
        if which == "thumbnail_times":
            r = _caught(lambda: clips.thumbnail_times(p, probe))
        elif which == "apply_all":
            r = _caught(lambda: clips.apply_all(p, probe))
        elif which == "resolve":
            r = [_caught(lambda t=t: clips.resolve(t, p.disc_for(t), probe)) for t in p.titles if t.clips]
        else:
            r = [_caught(lambda t=t: clips.apply(p, t, probe)) for t in p.titles if t.clips]
    finally:
        clips.os = saved
    return {"result": r, "asked": asked,
            "titles": [[t.chapters, t.chapter_names, t.chapter_posters, [c.duration for c in t.clips]]
                       for t in p.titles],
            "thumbs": [[m.id, b.id, b.thumb.time] for m in p.menus for b in m.buttons if b.thumb]}


def _clips_keys(p, facts, modes, cache):
    from oncemore import clips
    for t in p.titles:
        if t.id in modes:
            t.video_mode = modes[t.id]
    with _env({"ONCEMORE_CACHE": cache}):
        return [[[clips.clip_key(c, clips._sig(c.source)) for c in t.clips], clips.picture_key(t),
                 _caught(lambda t=t: clips.preview_path(p.base_dir, t, p.disc_for(t)))]
                for t in p.titles if t.clips]


def _join_check(paths, answers):
    from oncemore import clips
    asked = []
    return {"result": _caught(lambda: clips.join_check(paths, _probe_of(answers, asked))), "asked": asked}


# slideshow

def _show(d):
    d = copy.deepcopy(d)
    return slideshow.Slideshow(slides=[slideshow.Slide(**s) for s in d.pop("slides")], **d)


def _disc(standard, aspect):
    return project.Disc(label="X", standard=standard, aspect=aspect, target="DVD5", first_play=None)


def _show_case(d, standard, aspect, ks, frames, part, first, seconds, float_sum=None):
    show = _show(d)
    disc = _disc(standard, aspect)
    out = {"music": _caught(lambda: show.music), "duration": _caught(lambda: show.duration),
           "pan_zoom_of": [_caught(lambda k=k: show.pan_zoom_of(k)) for k in ks],
           "zoom": [_caught(lambda k=k, n=n: show.zoom(k, n)) for k in ks for n in frames],
           "starts": _caught(show.starts), "changes": _caught(show.changes), "fades": _caught(show.fades),
           "fade": _caught(lambda: show.fade), "canvas": _caught(lambda: list(slideshow.canvas(disc))),
           "hex": _caught(lambda: slideshow._hex(show.background_color)),
           "graph": _caught(lambda: list(slideshow.graph(show, disc))),
           "part": _caught(lambda: list(slideshow.graph(show, disc, tuple(part)))) if part else None,
           "music_graph": _caught(lambda: list(slideshow.music_graph(show, first))),
           "overrun": _caught(lambda: slideshow.overrun(show))}
    out["fit_to"] = _caught(lambda: slideshow.fit_to(show, seconds))
    out["after"] = [s.duration for s in show.slides]
    return out


def _show_path(d, standard, aspect, base, root, files, cache):
    root = root.replace("{impl}", "py")
    _write_files(root, files)
    show = _show(d)
    for s in show.slides:
        s.image = s.image.replace("{root}", root)
    if isinstance(show.audio, str):
        show.audio = show.audio.replace("{root}", root)
    elif isinstance(show.audio, list):
        show.audio = [a.replace("{root}", root) if isinstance(a, str) else a for a in show.audio]
    with _env({"ONCEMORE_CACHE": cache.replace("{root}", root)}):
        r = _caught(lambda: slideshow.output_path(base.replace("{root}", root), show, _disc(standard, aspect)))
    return _pid_free(r, root)


def _ffmpeg_recorder(calls, fail=None):
    """encode.run_ffmpeg as the case makes it: the call recorded, and its
    output (the last argument) written, unless it is to fail."""
    def run_ffmpeg(args, duration, log, on_progress, what=None, **kw):
        calls.append([list(args), duration, log, what, sorted(kw)])
        if fail is not None and len(calls) == fail:
            raise errors.ToolFailedError(f"{what} failed")
        os.makedirs(os.path.dirname(args[-1]) or ".", exist_ok=True)
        with open(args[-1], "wb") as f:
            f.write(b"VIDEO")
    return run_ffmpeg


def _show_render(d, standard, aspect, root, fail, ensure, float_sum=None):
    from oncemore import encode
    root = root.replace("{impl}", "py")
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    show = _show(d)
    calls, steps = [], []
    saved = encode.run_ffmpeg, slideshow.tools.require
    encode.run_ffmpeg = _ffmpeg_recorder(calls, fail)
    slideshow.tools.require = lambda *a, **kw: None     # (ffmpeg is the recorder)
    out = os.path.join(root, "cache", "show.mkv")
    try:
        if ensure:
            title = SimpleNamespace(source=out, slideshow=show, id="t1")
            rep = SimpleNamespace(step=lambda *a, **kw: steps.append([list(a), kw]),
                                  progress=lambda *a: steps.append(list(a)))
            r = _caught(lambda: [slideshow.ensure(title, _disc(standard, aspect), os.path.join(root, "log"), rep),
                                 slideshow.ensure(title, _disc(standard, aspect), os.path.join(root, "log"), rep)])
        else:
            r = _caught(lambda: slideshow.render(show, _disc(standard, aspect), out, os.path.join(root, "log")))
    finally:
        encode.run_ffmpeg, slideshow.tools.require = saved
    return _pid_free({"result": r, "calls": calls, "steps": steps, "files": _listing(root)}, root)


def _show_apply(p, facts, answers):
    asked = []
    probe = _probe_of(answers, asked)
    out = []
    for t in p.titles:
        if not t.slideshow:
            continue
        r = _caught(lambda t=t: slideshow.apply(t, p.disc, probe))
        out.append([r, t.source, [a.source for a in t.audio_tracks], t.chapters, t.chapter_names,
                    t.chapter_posters, [s.duration for s in t.slideshow.slides], t.slideshow.music_length])
    return {"titles": out, "asked": asked}


# videots and titlebuttons

def _videots(p, facts, answers):
    from oncemore import videots
    asked = []
    saved = videots.encode
    videots.encode = SimpleNamespace(probe=_probe_of(answers, asked))
    try:
        still = [_caught(lambda m=m: videots.still_time(m)) for m in p.menus]
    finally:
        videots.encode = saved

    def disc_of():
        d = videots.disc_of(p)
        return {"titles": [[k[0], k[1], n] for k, n in d.titles.items()],
                "vmgm": [d.vmgm.count, d.vmgm.entries],
                "sets": [[k, m.count, m.entries] for k, m in d.titlesets.items()]}
    return {"most": _caught(lambda: videots.menu_buttons_most(p)), "still": still, "asked": asked,
            "disc_of": _caught(disc_of)}


def _titlebuttons(p, facts, modes):
    from oncemore import titlebuttons
    out = []

    def vts(t, fps):
        # (vtskit's own TitleButtons, as the Rust driver prints the vtskit
        # crate's; §415)
        return [[x.start, x.end, [[list(b.rect), b.command.hex(), [b.up, b.down, b.left, b.right], b.auto]
                                  for b in x.buttons], list(x.highlight), list(x.select),
                 [x.first_button, x.button_offset]]
                for x in titlebuttons.vts_buttons(t, fps, [bytes([k + 1] * 8) for k in range(len(t.buttons))])]
    for t in p.titles:
        if t.id in modes:
            t.video_mode = modes[t.id]
        if not t.buttons:
            continue
        fps = project.title_fps(t, p.disc)
        out.append({"stretches": _caught(lambda t=t: [[a, b, [x.id for x in s]]
                                                      for a, b, s in titlebuttons.stretches(t, fps)]),
                    "colours": _caught(lambda t=t: titlebuttons.colours(t)),
                    "vts": _caught(lambda t=t, fps=fps: vts(t, fps))})
    return json.loads(json.dumps(out))


# linkfx

class _MenuBuilderStub:
    """MenuBuilder as linkfx uses it: the menu renderer is ffmpeg's, so the
    picture of a menu at rest is a file named after it (the seam)."""

    def __init__(self, project_, work, font=None):
        from oncemore.menu import display_width
        os.makedirs(work, exist_ok=True)
        self.work, self.dw = work, display_width(project_.disc)

    def render_base(self, m):
        path = os.path.join(self.work, f"base-{m.id}.png")
        with open(path, "wb") as f:
            f.write(m.id.encode("utf-8"))
        return path


def _linkfx(p, facts, root, fail):
    from oncemore import encode, linkfx
    root = root.replace("{impl}", "py")
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    calls = []
    saved = (linkfx.MenuBuilder, encode.run_ffmpeg)
    linkfx.MenuBuilder, encode.run_ffmpeg = _MenuBuilderStub, _ffmpeg_recorder(calls, fail)
    out = []
    try:
        for m in p.menus:
            for b in m.buttons:
                target = _caught(lambda b=b: (lambda x: x and x.id)(linkfx.target_menu(p, b)))
                done = None
                if b.transition_effect or b.id.startswith("p"):
                    done = _caught(lambda m=m, b=b: linkfx.render(
                        p, m, b, os.path.join(root, "fx", f"{m.id}-{b.id}.mkv"), "font.ttf",
                        os.path.join(root, "logs") if len(calls) % 2 else None))
                out.append([m.id, b.id, target, done])
    finally:
        linkfx.MenuBuilder, encode.run_ffmpeg = saved
    return _pid_free({"buttons": out, "calls": calls, "files": _listing(root)}, root)


# bdmenu

def _bdmenu(p, facts, sizes):
    from oncemore import bdmenu
    asked = []

    def probe(path):
        asked.append(path)
        return dict(sizes.get(path, {}))
    menus = [{"still": _caught(lambda m=m: bdmenu.plays_still(m)),
              "scaled": _caught(lambda m=m: _dump(bdmenu.scale_menu(m, p.disc, probe)))} for m in p.menus]
    return json.loads(json.dumps({"frame_map": _caught(lambda: list(bdmenu.frame_map(p.disc))),
                                  "unsupported": bdmenu.unsupported(p), "menus": menus, "asked": asked}))


def _bdmenu_pixels(look, width, height, pixels, rects, hl, sel, home):
    from oncemore import bdmenu
    look = bytes.fromhex(look)
    canvas = SimpleNamespace(width=width, height=height, pixels=bytes.fromhex(pixels))
    menu = SimpleNamespace(highlight_color=hl, select_color=sel)
    geoms = [SimpleNamespace(rect=tuple(r)) for r in rects]
    # (bdmvkit's own igs.Button, as the Rust driver prints the bdmvkit
    # crate's; §415)
    return {"states": _caught(lambda: [[_digest(x) for x in s]
                                       for s in bdmenu.popup_states(menu, geoms, canvas, look)]),
            "decorations": _caught(lambda: [list(d) for d in bdmenu.decorations(
                look, [tuple(r) for r in rects], width, height)]),
            "buttons": _caught(lambda: [
                [b.id, b.x, b.y, b.w, b.h, _digest(b.selected), b.selected == b.activated == b.normal,
                 [c.hex() for c in b.commands], b.nav, b.auto]
                for b in bdmenu.decoration_buttons(look, [tuple(r) for r in rects], width, height, home)]),
            "straight": [_caught(lambda i=i: list(bdmenu.straight(tuple(look[i:i + 4]))))
                         for i in range(0, min(len(look), 64), 4)],
            "over": [_caught(lambda i=i: list(bdmenu._over(tuple(look[i:i + 4]), tuple(look[i + 4:i + 8]))))
                     for i in range(0, min(len(look) - 4, 64), 4)]}


# convertmenu

def _convert(data, facts, title_id):
    from oncemore import convertmenu
    data = _resolve(data)
    with _facts(facts):
        try:
            new, rep = convertmenu.convert(data, title_id, facts.get("path", "/p/project.oncemore.json"))
            return {"data": new, "report": rep}
        except errors.OncemoreError as e:
            return {"error": _oerr(e)}


def _convert_file(root, text, facts, title_id):
    from oncemore import convertmenu
    root = root.replace("{impl}", "py")
    _write_files(root, {"project.oncemore.json": text})
    with _facts(dict(facts, path=os.path.join(root, "project.oncemore.json"))):
        r = _caught(lambda: convertmenu.convert_file(root, title_id))
    with open(os.path.join(root, "project.oncemore.json"), encoding="utf-8") as f:
        written = f.read()
    return _pid_free({"result": r, "written": written}, root)


def _page_ids(p, facts, bases):
    from oncemore import convertmenu
    return [convertmenu.page_ids(b, p) for b in bases]


# printables

class _PrintPath:
    def __init__(self, facts):
        self.facts = _Path(facts)

    def isfile(self, p):
        return self.facts.isfile(p)

    def __getattr__(self, name):
        return getattr(os.path, name)


def _printables(p, facts, root, parts, case, paper, font, fail):
    from oncemore import printables
    root = root.replace("{impl}", "py")
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(os.path.join(root, "exports"))
    if isinstance(font, str):
        font = font.replace("{root}", root)
    ran = []

    def run(cmd, cwd=None, what=None, **kw):
        texts = [[n, open(os.path.join(cwd, n), encoding="utf-8").read()]
                 for n in re.findall(r"textfile=(t\d+\.txt)", " ".join(cmd))] if cwd else []
        ran.append([list(cmd), what, texts])
        if fail is not None and len(ran) == fail:
            raise errors.ToolFailedError(f"{what} failed")
        with open(os.path.join(cwd or "", cmd[-1]), "wb") as f:
            f.write(f"JPEG {os.path.basename(cmd[-1])}".encode())
    work = []

    def mkdtemp(prefix=""):
        d = tempfile.mkdtemp(prefix=prefix)
        work.append(d)
        return d
    saved = (printables.tools, printables.find_font, printables.os, printables.tempfile)
    printables.tools = SimpleNamespace(find=lambda n: n, require=lambda *a, **kw: None, run=run)
    printables.find_font = lambda explicit=None, text="": font
    printables.os = SimpleNamespace(path=_PrintPath(facts), makedirs=os.makedirs, replace=os.replace)
    printables.tempfile = SimpleNamespace(mkdtemp=mkdtemp)
    try:
        r = _caught(lambda: printables.make(p, os.path.join(root, "exports"), parts, case, paper))
    finally:
        printables.tools, printables.find_font, printables.os, printables.tempfile = saved
    pdfs = {}
    for n in sorted(os.listdir(os.path.join(root, "exports"))):
        with open(os.path.join(root, "exports", n), "rb") as f:
            pdfs[n] = _digest(f.read())
    out = {"result": r, "ran": ran, "pdfs": pdfs, "work_left": [os.path.exists(w) for w in work],
           "programme": printables.programme(p), "title": printables.disc_title(p),
           "background": list(printables.background_of(p))}
    text = json.dumps(out)
    for w in work:
        text = text.replace(json.dumps(w)[1:-1], "{work}")
    return _pid_free(json.loads(text), root)


def _pdf(root, size, images, drawing):
    from oncemore import printables
    root = root.replace("{impl}", "py")
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    paths = []
    for i, (data, w, h) in enumerate(images):
        path = os.path.join(root, f"im{i}.jpg")
        with open(path, "wb") as f:
            f.write(bytes.fromhex(data))
        paths.append((path, w, h))
    r = _caught(lambda: printables.write_pdf(os.path.join(root, "out.pdf"), size, paths, drawing))
    out = None
    if os.path.exists(os.path.join(root, "out.pdf")):
        with open(os.path.join(root, "out.pdf"), "rb") as f:
            out = f.read().hex()
    return {"result": r, "pdf": out}


# psdmenu

def _psd_import(source, data, menu_id, root, rel_base):
    from oncemore import psdmenu
    root = root.replace("{impl}", "py")
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    path = source.replace("{root}", root)
    ran, work = [], []

    def run(cmd, log=None, what=None, timeout=None):
        ran.append([list(cmd), what, timeout])
        with open(cmd[-1], "wb") as f:
            f.write(b"PNG")

    def mkdtemp(prefix=""):
        d = tempfile.mkdtemp(prefix=prefix)
        work.append(d)
        return d
    saved = (psdmenu.tools, psdmenu.tempfile)
    psdmenu.tools = SimpleNamespace(find=lambda n: n, require=lambda *a, **kw: None, run=run)
    psdmenu.tempfile = SimpleNamespace(mkdtemp=mkdtemp)
    try:
        r = _caught(lambda: list(psdmenu.import_psd(path, copy.deepcopy(data), menu_id,
                                                    os.path.join(root, "menus"), os.path.join(root, rel_base))))
    finally:
        psdmenu.tools, psdmenu.tempfile = saved
    written = {}
    for dirpath, dirs, names in os.walk(root):
        for n in names:
            p = os.path.join(dirpath, n)
            with open(p, "rb") as f:
                written[os.path.relpath(p, root)] = _digest(f.read())
    text = json.dumps({"result": r, "ran": ran, "written": dict(sorted(written.items())),
                       "work_left": [os.path.exists(w) for w in work]})
    for w in work:
        text = text.replace(json.dumps(w)[1:-1], "{work}")
    return _pid_free(json.loads(text), root)


def _psd_parts(source, names, used, data, pages):
    """slug, guess_action, and a document's layers: their opacity, the
    union and clip of their bounds, the alpha union over a box."""
    from oncemore import psd, psdmenu
    used = set(used)
    out = {"slugs": [[psdmenu.slug(n, used), sorted(used)] for n in names],
           "guess": [_caught(lambda n=n: list(psdmenu.guess_action(n, data, pages))) for n in names]}
    if source is not None:
        try:
            doc = psd.read_psd(bytes.fromhex(source))
        except psd.PsdError as e:
            out["doc"] = str(e)
            return out
        layers = list(doc.walk())
        out["opacity"] = [round(psdmenu._opacity(x), 12) for x in layers]
        box = psdmenu._union([x.bounds for x in layers if not x.is_group and not x.is_empty])
        out["union"] = box and list(box)
        clip = psdmenu._clip(box, doc.width, doc.height)
        out["clip"] = clip and list(clip)
        if clip:
            out["alpha"] = _caught(lambda: (lambda w, h, b: [w, h, _digest(b)])(
                *psdmenu._alpha_union(layers, clip)))
    return out


FUNCTIONS.update({
    "report.reporter": _report,
    "report.eta": _eta,
    "scenes.settings": lambda s, t, g: _caught(lambda: list(__import__(
        "oncemore.scenes", fromlist=["x"]).settings(s, t, g))),
    "scenes.detect": _scenes_detect,
    "soundlevels.command": lambda path, stream: __import__(
        "oncemore.soundlevels", fromlist=["x"]).command(path, stream),
    "soundlevels.read": lambda text: __import__("oncemore.soundlevels", fromlist=["x"]).read(text),
    "avchd.built": _on_built(lambda p, facts, copied: {
        "cap": _caught(lambda: __import__("oncemore.avchd", fromlist=["x"]).video_cap(p)),
        "issues": _caught(lambda: __import__("oncemore.avchd", fromlist=["x"]).issues(p, copied))}),
    "avchd.name_of": lambda name: __import__("oncemore.avchd", fromlist=["x"]).name_of(name),
    "avchd.lay_out": _avchd_lay_out,
    "iso.command": lambda *a: _caught(lambda: __import__("oncemore.iso", fromlist=["x"]).command(*a)),
    "iso.entries": _iso_entries,
    "iso.make": _iso_make,
    "clips.apply": _on_built(_clips_apply),
    "clips.keys": _on_built(_clips_keys),
    "clips.rate": lambda info: __import__("oncemore.clips", fromlist=["x"])._rate(info),
    "clips.join_check": _join_check,
    "slideshow.show": _show_case,
    "slideshow.output_path": _show_path,
    "slideshow.render": _show_render,
    "slideshow.apply": _on_built(_show_apply),
    "videots.ycc": lambda c: list(__import__("oncemore.videots", fromlist=["x"]).ycc(c)),
    "videots.clock": lambda s, fps: __import__("oncemore.videots", fromlist=["x"]).clock(s, fps),
    "videots.built": _on_built(_videots),
    "titlebuttons.built": _on_built(_titlebuttons),
    "linkfx.built": _on_built(_linkfx),
    "bdmenu.built": _on_built(_bdmenu),
    "bdmenu.pixels": _bdmenu_pixels,
    "convertmenu.convert": _convert,
    "convertmenu.convert_file": _convert_file,
    "convertmenu.page_ids": _on_built(_page_ids),
    "printables.make": _on_built(_printables),
    "printables.pdf": _pdf,
    "printables.small": lambda mm, pts, secs: [
        [__import__("oncemore.printables", fromlist=["x"]).px(x) for x in mm],
        [__import__("oncemore.printables", fromlist=["x"]).pt_px(x) for x in pts],
        [_caught(lambda s=s: __import__("oncemore.printables", fromlist=["x"]).clock(s)) for s in secs],
        [__import__("oncemore.printables", fromlist=["x"])._circle(*c) for c in zip(mm, pts, secs[:len(mm)])]],
    "psdmenu.import": _psd_import,
    "psdmenu.parts": _psd_parts,
})

# -- step 7b (DECISIONS §414) -----------------------------------------------------------
#
# discimage, discread, usertemplates, userstyles, batch and update. What
# they ask of a library (udfkit), a program (ffprobe, curl) or another
# module (encode, build, settings' file) is answered by the case and
# recorded; the Rust driver does the same.

def _files7(root, files):
    """The case's folder: text (str), bytes ({"hex"}), an empty file of a
    size ({"size"}: sparse) or a folder (None)."""
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    for rel, data in files.items():
        p = os.path.join(root, rel)
        if data is None:
            os.makedirs(p, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            if isinstance(data, dict) and "hex" in data:
                f.write(bytes.fromhex(data["hex"]))
            elif isinstance(data, dict):
                f.truncate(data["size"])
            else:
                f.write(data.encode("utf-8"))
        os.utime(p, ns=(MTIME_NS, MTIME_NS))


def _left7(root, v):
    """`v` with the folder left: every file and folder, the text of each
    .json file and the SHA-256 of every other file; the folder as {folder}."""
    texts = []
    for dirpath, dirs, names in os.walk(root):
        for n in names:
            p = os.path.join(dirpath, n)
            with open(p, "rb") as f:
                b = f.read()
            texts.append([os.path.relpath(p, root),
                          b.decode("utf-8", "replace") if n.endswith(".json") else hashlib.sha256(b).hexdigest()])
    return _pid_free(dict(v, files=_listing(root), texts=sorted(texts)), root)


# usertemplates and userstyles

def _templates_run(root, files, ops, minor=None):
    from oncemore import usertemplates as u
    root = root.replace("{impl}", "py")
    _files7(root, files)
    out = []
    with _env({"ONCEMORE_TEMPLATES": os.path.join(root, "lib")}):
        for op, *a in ops:
            f = {"list": lambda: u.list_templates(),
                 "save": lambda: u.save(a[0], a[1], os.path.join(root, a[2])),
                 "delete": lambda: u.delete(a[0]),
                 "apply": lambda: u.apply(a[0], a[1], os.path.join(root, a[2]), a[3]),
                 "folder": lambda: u._folder(a[0])}[op]
            out.append(_caught(f))
    return _left7(root, {"ops": out})


def _templates_pure(kind, *a):
    from oncemore import usertemplates as u
    f = {"targets": lambda: sorted(u._targets(a[0])),
         "link_ok": lambda: u._link_ok(a[0], set(a[1])),
         "file_like": lambda: bool(u._FILE_RE.search(a[0])),
         "slug": lambda: u._slug(a[0])}[kind]
    return _caught(f)


def _libraries7(env):
    from oncemore import userstyles, usertemplates
    with _env(env):
        return [usertemplates.library(), userstyles.library()]


def _styles_run(root, files, ops, fc, minor=None):
    import subprocess
    from oncemore import userstyles as u
    root = root.replace("{impl}", "py")
    _files7(root, files)
    spec = _Fc(fc)
    saved = fontfaces.shutil, fontfaces.subprocess
    fontfaces.shutil = SimpleNamespace(which=spec.which)
    fontfaces.subprocess = SimpleNamespace(run=spec.run, SubprocessError=subprocess.SubprocessError)
    out = []
    try:
        with _env({"ONCEMORE_STYLES": os.path.join(root, "styles")}):
            for op, *a in ops:
                fontfaces.font.cache_clear()
                fontfaces.faces.cache_clear()
                f = {"list": lambda: u.list_styles(),
                     "save": lambda: u.save(a[0], a[1], os.path.join(root, a[2])),
                     "apply": lambda: u.apply(a[0], os.path.join(root, a[1])),
                     "delete": lambda: u.delete(a[0])}[op]
                out.append(_caught(f))
    finally:
        fontfaces.shutil, fontfaces.subprocess = saved
        fontfaces.font.cache_clear()
        fontfaces.faces.cache_clear()
    return _left7(root, {"ops": out, "asked": spec.asked})


# discimage: udfkit's writers and reader as the case answers them

def _udf7(answer, asked):
    from oncemore._vendor.udfkit.errors import UdfError

    def lib(what):
        def run(*a, **kw):
            asked.append([what, list(a), kw])
            if "udf" in answer:
                raise UdfError(answer["udf"])
            if "raise" in answer:
                raise {"OSError": OSError, "ValueError": ValueError}[answer["raise"]](answer["message"])
            return answer["ok"]
        return run
    return lib


def _discimage(name, args, kw, answer):
    from oncemore import discimage
    asked = []
    lib = _udf7(answer, asked)
    saved = discimage.dvd, discimage.bluray, discimage.info
    discimage.dvd = SimpleNamespace(write_image=lib("dvd.write_image"), plan_image=lib("dvd.plan_image"))
    discimage.bluray = SimpleNamespace(write_image=lib("bluray.write_image"))
    discimage.info = SimpleNamespace(volume_names=lib("info.volume_names"))
    try:
        r = _caught(lambda: getattr(discimage, name)(*args, **kw))
    finally:
        discimage.dvd, discimage.bluray, discimage.info = saved
    return {"result": r, "asked": asked}


# discread

def _disc_read(root, files, rel):
    from oncemore import discread
    root = root.replace("{impl}", "py")
    _files7(root, files)
    p = os.path.join(root, rel)
    return _pid_free({"names": _caught(lambda: sorted(discread.open_disc(p).names)),
                      "titles": _caught(lambda: discread.read_disc(p)),
                      "label": _caught(lambda: discread.disc_label(p))}, root)


def _disc_copy(root, files, rel, title, dest):
    from oncemore import discread
    root = root.replace("{impl}", "py")
    _files7(root, files)
    p = os.path.join(root, rel)
    got = []

    def copy():
        t = title if isinstance(title, dict) else discread.read_disc(p)[title]
        return discread.copy_title(p, t, os.path.join(root, dest), lambda d, n: got.append([d, n]))
    return _left7(root, {"result": _caught(copy), "progress": got})


def _disc_import(root, files, rel, data, numbers, proj, write, host):
    from oncemore import discread, encode, tools
    root = root.replace("{impl}", "py")
    _files7(root, files)
    asked, got, whys = [], [], list(host["why"])

    def find(name):
        asked.append(["find", name])
        return "/usr/bin/" + name

    def run(cmd, **kw):
        asked.append(["run", cmd])
        return SimpleNamespace(stdout=host["streams"].get(os.path.basename(cmd[-1]), ""))

    def probe(path):
        asked.append(["probe", path])
        if host["probe"] == "error":
            raise errors.ToolFailedError(f"cannot read {path}")
        return dict(host["probe"])

    def gop(path):
        asked.append(["gop", path])
        return host["gop"]

    def why(info, disc):
        asked.append(["compliance", info, {k: getattr(disc, k) for k in
                                           ("label", "standard", "aspect", "target", "first_play")}])
        return whys.pop(0) if whys else None
    saved = discread.subprocess, tools.find, encode.probe, encode.longest_gop, encode.dvd_compliance
    discread.subprocess = SimpleNamespace(run=run)
    tools.find, encode.probe, encode.longest_gop, encode.dvd_compliance = find, probe, gop, why
    try:
        r = _caught(lambda: list(discread.import_titles(
            os.path.join(root, rel), data, os.path.join(root, proj), numbers, write,
            lambda d, n: got.append([d, n]))))
    finally:
        (discread.subprocess, tools.find, encode.probe, encode.longest_gop,
         encode.dvd_compliance) = saved
    return _left7(root, {"result": r, "asked": asked, "progress": got})


# batch

def _batch_inspect(spec, log):
    def inspect(p, reporter=None, prepare=False, capacity=None):
        log.append(["inspect", p.disc.label, [t.id for t in p.titles], prepare])
        if p.disc.label in spec.get("broken", []):
            raise errors.OncemoreError(f"cannot read the media of {p.disc.label}")
        if p.disc.label in spec.get("bad", []):
            raise errors.ProjectError("the media is bad", [errors.issue("titles.0.source", "cannot be read")])
        return {}, {}
    return inspect


def _jobs7(jobs):
    return [[n, row, {"label": p.disc.label, "name": p.disc.name, "titles": [t.id for t in p.titles]}]
            for n, row, p in jobs]


def _batch_case(root, files, kind, template, sessions, a, spec, minor=None):
    import datetime
    from oncemore import batch
    from oncemore import build as buildmod
    root = root.replace("{impl}", "py")
    _files7(root, files)
    log = []
    when = datetime.datetime(2026, 1, 2, 3, 4, 5, 678, tzinfo=datetime.timezone.utc)

    def build_iso(p, image, reporter, fast, keep_work, iso_tool, build_dir, cache):
        log.append(["build_iso", p.disc.label, image, fast, keep_work, iso_tool, build_dir, cache])
        s = spec.get("builds", {}).get(p.disc.label, {})
        if "fail" in s:
            raise errors.OncemoreError(s["fail"])
        for rel, h in s.get("disc", {}).items():
            path = os.path.join(build_dir, "disc", rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(bytes.fromhex(h))
        if "image" in s:
            with open(image, "wb") as f:
                f.write(bytes.fromhex(s["image"]))
        return {"warnings": s.get("warnings", [])}

    def volume_names(path):
        log.append(["volume_names", path])
        return dict(spec["names"][os.path.basename(path)])

    class Reporter:
        def step(self, step, message, item=None):
            log.append(["step", step, message, item])

    saved = (buildmod.inspect, buildmod.build_iso, buildmod._remove_on_failure, batch.datetime, batch.discimage)
    buildmod.inspect = _batch_inspect(spec, log)
    buildmod.build_iso = build_iso
    buildmod._remove_on_failure = lambda d, e: log.append(["remove", d, type(e).__name__, str(e)])
    batch.datetime = SimpleNamespace(datetime=SimpleNamespace(now=lambda tz: when), timezone=datetime.timezone)
    batch.discimage = SimpleNamespace(volume_names=volume_names)
    t, s = os.path.join(root, template), os.path.join(root, sessions)
    try:
        with _real_files():
            if kind == "plan":
                r = _caught(lambda: _jobs7(batch.plan(t, s, a)))
            else:
                r = _caught(lambda: batch.run(t, s, os.path.join(root, a[0]), Reporter(), fast=a[1], cache=a[2]))
    finally:
        (buildmod.inspect, buildmod.build_iso, buildmod._remove_on_failure, batch.datetime,
         batch.discimage) = saved
    return _left7(root, {"result": r, "log": log})


def _batch_sessions(root, files, rel):
    from oncemore import batch
    root = root.replace("{impl}", "py")
    _files7(root, files)
    return _pid_free(_caught(lambda: list(batch.read_sessions(os.path.join(root, rel)))), root)


# update: the HTTPS fetch as the case answers it, each request recorded
# as the /usr/bin/curl command the Rust port runs for it

def _curl7(req):
    t = str(req.timeout)
    a = ["/usr/bin/curl", "-q", "--silent", "--show-error", "--http1.1", "--proto", "=https", "--proto-redir",
         "=https", "--max-redirs", "0", "--globoff", "--path-as-is", "--connect-timeout", t, "--speed-limit", "1",
         "--speed-time", t, "--include", "--suppress-connect-headers"]
    for k, v in req.headers.items():
        a += ["--header", f"{k}: {v}"]
    if not any(k.lower() == "accept" for k in req.headers):
        a += ["--header", "Accept:"]
    a += ["--header", "Accept-Encoding: identity", "--header", "Connection: close"]
    if sys.platform == "darwin" and os.path.isfile("/etc/ssl/cert.pem"):
        a += ["--cacert", "/etc/ssl/cert.pem"]
    return a + ["--url", req._full_url]


@contextlib.contextmanager
def _fetch7(replies, asked):
    import http.client
    import urllib.error
    import urllib.request
    import urllib.response
    replies = list(replies)
    real = urllib.request.HTTPSHandler

    class Fake(real):
        def __init__(self, context=None):
            super().__init__()

        def https_open(self, req):
            asked.append(_curl7(req))
            if not replies:
                raise urllib.error.URLError("no more replies")
            r = replies.pop(0)
            if "error" in r:
                raise urllib.error.URLError(r["error"])
            head = "".join(f"{k}: {v}\r\n" for k, v in r["headers"]) + "\r\n"
            msg = http.client.parse_headers(io.BytesIO(head.encode("latin-1")))
            resp = urllib.response.addinfourl(io.BytesIO(bytes.fromhex(r["body"])), msg, req.full_url, r["status"])
            resp.msg = r["reason"]
            return resp
    urllib.request.HTTPSHandler = Fake
    try:
        yield
    finally:
        urllib.request.HTTPSHandler = real


def _update_check(replies, machine, minor=None):
    from oncemore import update
    asked = []
    with _fetch7(replies, asked):
        r = _caught(lambda: update.check(machine))
    return {"result": r, "asked": asked}


def _update_download(root, files, asset, folder, replies):
    from oncemore import update
    root = root.replace("{impl}", "py")
    _files7(root, files)
    asked, got = [], []
    with _fetch7(replies, asked), _env({"HOME": os.path.join(root, "home")}):
        r = _caught(lambda: update.download(asset, folder and os.path.join(root, folder),
                                            lambda d, n: got.append([d, n])))
    return _left7(root, {"result": r, "asked": asked, "progress": got})


def _update_url(url):
    import urllib.parse
    from oncemore import update

    def split():
        u = urllib.parse.urlsplit(url)
        return list(u) + [u.hostname]
    return {"split": _caught(split), "allowed": _caught(lambda: update._allowed(url))}


def _update_version(v):
    from oncemore import __version__, update
    return _caught(lambda: [list(update.version_tuple(v)), update.version_tuple(v) > update.version_tuple(__version__)])


def _start7(settings, done, now):
    # (gui/server.py's api_post_update_start_check: why it is not made)
    if settings.update_at_start() is not True:
        return "off"
    if done:
        return "launch"
    if not settings.update_check_due(now):
        return "day"
    settings.note_update_check(now)
    return None


def _update_settings(data, env, ops):
    from oncemore import settings
    state = {"data": copy.deepcopy(data)}
    saved = settings.load, settings.save
    settings.load = lambda: copy.deepcopy(state["data"])
    settings.save = lambda d: state.__setitem__("data", copy.deepcopy(d))
    out = []
    try:
        with _env({"ONCEMORE_UPDATE_AT_START": env}):
            for op, *a in ops:
                f = {"env": settings.update_at_start_env, "at_start": settings.update_at_start,
                     "set_at_start": lambda: settings.set_update_at_start(a[0]),
                     "last_check": settings.update_last_check,
                     "due": lambda: settings.update_check_due(a[0]),
                     "note": lambda: settings.note_update_check(a[0]),
                     "skipped": settings.update_skipped,
                     "set_skipped": lambda: settings.set_update_skipped(a[0]),
                     "start": lambda: _start7(settings, a[0], a[1])}[op]
                out.append([_caught(f), copy.deepcopy(state["data"])])
    finally:
        settings.load, settings.save = saved
    return out


FUNCTIONS.update({
    "usertemplates.run": _templates_run,
    "usertemplates.pure": _templates_pure,
    "usertemplates.library": _libraries7,
    "userstyles.run": _styles_run,
    "discimage.call": _discimage,
    "discread.read": _disc_read,
    "discread.copy": _disc_copy,
    "discread.import": _disc_import,
    "discread.frames": lambda h: _caught(lambda: (lambda f, r: [f, r, __import__(
        "oncemore.discread", fromlist=["x"]).seconds_of(f, r)])(*__import__(
            "oncemore.discread", fromlist=["x"]).frames_of(bytes.fromhex(h)))),
    "batch.sessions": _batch_sessions,
    "batch.fill": lambda v, row: list(__import__("oncemore.batch", fromlist=["x"]).fill(v, row)),
    "batch.case": _batch_case,
    "update.url": _update_url,
    "update.version": _update_version,
    "update.mac_kind": lambda m: __import__("oncemore.update", fromlist=["x"]).mac_kind(m),
    "update.check": _update_check,
    "update.download": _update_download,
    "update.settings": _update_settings,
})


# -- step 7a (DECISIONS §413): tools, settings, captions, encode, later, contract, silencechapters
try:
    import rust_parity_cli7a  # noqa: E402
except ImportError:  # imported as tests.rust_parity_cli
    from tests import rust_parity_cli7a  # noqa: E402

rust_parity_cli7a.RECORDED.append(_Font)
FUNCTIONS.update(rust_parity_cli7a.FUNCTIONS7A)
# step 7c (DECISIONS §415): the library crates, on the calls oncemore makes
from tests import rust_parity_libs as _libs  # noqa: E402

FUNCTIONS.update(_libs.FUNCTIONS)
FUNCTIONS["libs.vtskit.disc"] = _on_built(lambda p, facts: _libs.disc_case(p))
# step 7e: the command line (DECISIONS §417)
from tests import rust_parity_cmdline  # noqa: E402
FUNCTIONS.update({"cli.parse": rust_parity_cmdline.parse_case, "cli.run": rust_parity_cmdline.run_case})
# -- step 8b (DECISIONS §420): bluray and burn
try:
    import rust_parity_cli8b  # noqa: E402
except ImportError:  # imported as tests.rust_parity_cli
    from tests import rust_parity_cli8b  # noqa: E402
FUNCTIONS.update(rust_parity_cli8b.FUNCTIONS8B)

# step 8a: the menu renderer (DECISIONS §419)
from tests import rust_parity_cli8a  # noqa: E402
FUNCTIONS.update(rust_parity_cli8a.functions(_project))

# step 8c (DECISIONS §421): web, scaffold, testdisc, projecttemplates, clipboard, buildqueue
try:
    import rust_parity_cli8c  # noqa: E402
except ImportError:  # imported as tests.rust_parity_cli
    from tests import rust_parity_cli8c  # noqa: E402
FUNCTIONS.update(rust_parity_cli8c.FUNCTIONS8C)

# step 8f: the library hooks and the build (DECISIONS §423)
from tests import rust_parity_cli8f  # noqa: E402
FUNCTIONS.update(rust_parity_cli8f.FUNCTIONS8F)


def main(argv):
    with open(argv[1], encoding="utf-8") as f:
        cases = json.load(f)
    out = []
    for case in cases:
        try:
            line = {"ok": FUNCTIONS[case["fn"]](*case["args"])}
        except Exception as e:
            line = {"raise": type(e).__name__, "message": str(e)}
        out.append(json.dumps(line))
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))


if __name__ == "__main__":
    main(sys.argv)
