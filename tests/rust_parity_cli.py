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
import json
import os
import posixpath
import random
import shutil
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from oncemore import (author, chapterfile, encodepresets, errors, fontfaces, graph, layerbreak, lpcmfix,  # noqa: E402
                      navigation, navscript, presets, project, pulldown, request, schemalite, simulate,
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
    space.os = SimpleNamespace(stat=stat, path=SimpleNamespace(abspath=posixpath.abspath, dirname=posixpath.dirname,
                                                               isdir=lambda p: p in dirs))
    space.shutil = SimpleNamespace(disk_usage=usage)
    try:
        out = _try(lambda: space.check([tuple(n) for n in needs], SimpleNamespace(warn=warned.append)))
    finally:
        space.os, space.shutil = saved
    out["warnings"] = warned
    return out


FUNCTIONS = {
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
                                   project.audio_track_limit(fmt)],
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
    "subtitles.timecode_seconds": subtitles.timecode_seconds,
    "lpcmfix.fix_file": _fix_file,
    "typeset.wrap": lambda text, measure, width: typeset.wrap(text, _measure(measure), width),
    "typeset.wide": typeset.wide,
}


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
