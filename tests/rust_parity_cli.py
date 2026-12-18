"""The Python side of the Rust parity test: `python tests/rust_parity_cli.py
CASES.json` runs each case (a function of oncemore's ported modules and
its arguments) and prints one line a case, {"ok": result} or {"raise":
class, "message": str(e)}, exactly as the Rust driver (`oncemore-core
parity CASES.json`, rust/src/main.rs) prints it. It calls oncemore's own
functions; nothing here works anything out."""

import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from oncemore import errors, navigation, navscript, project, schemalite, typeset, uops  # noqa: E402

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
