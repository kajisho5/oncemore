"""The Python side of the Rust parity test: `python tests/rust_parity_cli.py
CASES.json` runs each case (a function of oncemore's ported modules and
its arguments) and prints one line a case, {"ok": result} or {"raise":
class, "message": str(e)}, exactly as the Rust driver (`oncemore-core
parity CASES.json`, rust/src/main.rs) prints it. It calls oncemore's own
functions; nothing here works anything out."""

import copy
import dataclasses
import json
import os
import posixpath
import shutil
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from oncemore import (author, errors, fontfaces, lpcmfix, navigation, navscript, project, schemalite,  # noqa: E402
                      slideshow, subtitles, typeset, uops)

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


def _build(data, facts):
    data = copy.deepcopy(_resolve(data))
    path = _Path(facts)
    font = _Font(facts["font"]) if facts.get("font") else None
    saved = (project.os, project._label_font, slideshow.output_path)
    project.os = SimpleNamespace(path=path, sep="/")
    project._label_font = lambda disc: font
    slideshow.output_path = lambda base, show, disc: (
        f"slideshow:{base}:{len(show.slides)}:{disc.standard}:{disc.aspect}")
    try:
        p = project.build_project(data, facts.get("path", "/p/project.oncemore.json"),
                                  check_files=facts.get("check_files", True),
                                  slots=facts.get("slots", False), fmt=facts.get("fmt"))
    except errors.ProjectError as e:
        return {"error": str(e), **errors.coded(e), "issues": e.issues}
    finally:
        project.os, project._label_font, slideshow.output_path = saved
    model = _dump(p)
    model["scripts"] = {k: repr(v) for k, v in p.scripts.items()}
    return {"project": model, "derived": _derived(p)}


def _fix_file(src, out, chunk):
    """lpcmfix.fix_file on a copy of `src` at `out` ({impl} named "py"; the
    Rust driver's is "rs"), which the test then compares byte for byte."""
    out = out.replace("{impl}", "py")
    if src is not None:
        shutil.copyfile(src, out)
    return lpcmfix.fix_file(out, chunk)


FUNCTIONS = {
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
