"""Step 8f of the Rust port (DECISIONS §423): the Python side.

`hooks.*`: step 7c's udfkit and dvdcc calls replayed through
oncemore.discimage and oncemore.captions (the Rust side goes through the
ported modules on the crates, rust/src/parity8f.rs).

`dvdbuild.run`: build.py's DVD side (inspect, build, build_iso, transcode,
encode_status, script_issues) on a project in a folder copied from the
case's world. What the build asks of the modules not ported yet and of the
programs is patched here: each such call is recorded as [name, its
arguments] and answered from the case (rust/src/parity8f_build.rs says how);
the reporter's calls are recorded among them. The rest runs for real: the
encode planning, clips, slideshow fitting, author's XML, lpcmfix, the cache,
space, the ISO writer (udfkit) and the layer break.
"""

import contextlib
import dataclasses
import fractions
import functools
import hashlib
import json
import math
import os
import shutil
import sys
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from oncemore import (bdmenu, bluray, build, encode, errors, h264disc, linkfx, settings, slideshow, space,  # noqa: E402
                      splitdisc, subtitles, titlebuttons, tools, videots)
from oncemore import menu as menu_module  # noqa: E402
from oncemore._vendor.vtskit.errors import VtsError  # noqa: E402
from tests import rust_parity_libs as libs  # noqa: E402

ONCEMORE = {"OncemoreError": errors.OncemoreError, "ProjectError": errors.ProjectError,
            "MissingToolsError": errors.MissingToolsError, "ToolFailedError": errors.ToolFailedError,
            "Cancelled": errors.Cancelled}
OTHER = {"CannotCopy": h264disc.CannotCopy,
         "VtsError": VtsError, "OSError": OSError, "ValueError": ValueError, "KeyError": KeyError,
         "RuntimeError": RuntimeError, "KeyboardInterrupt": KeyboardInterrupt}


def plain(v):
    """As JSON: Fractions as {"$frac": [n, d]}, tuples as lists, a cue as
    its fields, infinity as "inf"."""
    if isinstance(v, fractions.Fraction):
        return {"$frac": [v.numerator, v.denominator]}
    if isinstance(v, subtitles.Cue):
        return plain(dataclasses.asdict(v))
    if isinstance(v, float) and math.isinf(v):
        return "inf"
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    return v


def fracs(v):
    if isinstance(v, dict):
        if set(v) == {"$frac"}:
            return fractions.Fraction(*v["$frac"])
        return {k: fracs(x) for k, x in v.items()}
    if isinstance(v, list):
        return [fracs(x) for x in v]
    return v


def fill(v, args):
    """{arg:KEY} in an answer's strings: the call's argument KEY."""
    if isinstance(v, str) and "{arg:" in v:
        for k, a in args.items():
            v = v.replace("{arg:%s}" % k, a if isinstance(a, str) else _repr(a))
        return v
    if isinstance(v, list):
        return [fill(x, args) for x in v]
    if isinstance(v, dict):
        return {k: fill(x, args) for k, x in v.items()}
    return v


def _repr(a):
    return repr(a) if not isinstance(a, list) else repr(a)


def answer_error(r):
    cls, message = r[0], r[1]
    extra = r[2] if len(r) > 2 else {}
    if cls == "ProjectError":
        return errors.ProjectError(message, extra.get("issues"), code=extra.get("code"),
                                   params=extra.get("params"))
    if cls in ONCEMORE:
        return ONCEMORE[cls](message, hint=extra.get("hint"), details=extra.get("details"),
                             code=extra.get("code"), params=extra.get("params"))
    return OTHER.get(cls, RuntimeError)(message)


def oerr(e):
    return {"class": type(e).__name__, "message": str(e), "hint": e.hint, "code": e.code,
            "params": e.params, "details": e.details, "issues": getattr(e, "issues", None)}


def outcome(f):
    try:
        return {"ok": plain(f())}
    except errors.OncemoreError as e:
        return {"error": plain(oerr(e))}
    except (Exception, KeyboardInterrupt) as e:
        return {"raise": type(e).__name__, "message": str(e)}


def listing(root):
    out = []
    for dirpath, dirs, names in os.walk(root):
        for d in dirs:
            out.append([os.path.relpath(os.path.join(dirpath, d), root), None])
        for n in names:
            p = os.path.join(dirpath, n)
            rel = os.path.relpath(p, root)
            with open(p, "rb") as f:
                b = f.read()
            out.append([rel, len(b), None if rel.endswith(".iso") else hashlib.sha256(b).hexdigest()])
    return sorted(out, key=lambda x: x[0])


def title_state(t):
    return {"id": t.id, "source": t.source, "chapters": t.chapters, "video_mode": t.video_mode,
            "audio_bitrate": t.audio_bitrate, "lpcm_depth": t.lpcm_depth,
            "lpcm_dither": t.lpcm_dither, "dts_hd": t.dts_hd, "audio_peak_bps": t.audio_peak_bps,
            "bd_copy": t.bd_copy, "bd_headers": t.bd_headers}


class World:
    """The case's answers and what was asked."""

    def __init__(self, spec):
        self.queues = {k: list(v) for k, v in (spec.get("answers") or {}).items()}
        self.defaults = spec.get("defaults") or {}
        self.calls = []
        self.run = spec["run"]
        self.temps = 0

    def ask(self, name, args):
        args = plain(args)
        self.calls.append([name, args])
        q = self.queues.get(name)
        by = f"{name}|{args['path']}" if isinstance(args, dict) and isinstance(args.get("path"), str) else None
        a = q.pop(0) if q else self.defaults.get(by, self.defaults.get(name))
        a = fill(a or {}, args)
        for dst, src in a.get("files") or []:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
        for dst, src in a.get("trees") or []:
            shutil.copytree(src, dst, dirs_exist_ok=True)
        if "raise" in a:
            raise answer_error(a["raise"])
        return a.get("ok")

    def mkdtemp(self, prefix="tmp"):
        self.temps += 1
        d = os.path.join(self.run, "tmp", f"{prefix}{self.temps}")
        os.makedirs(d, exist_ok=True)
        return d


class Reporter:
    def __init__(self, world):
        self.w = world

    def _add(self, what, *args):
        self.w.calls.append([f"rep.{what}"] + plain(list(args)))

    def step(self, step, message, item=None):
        self._add("step", step, message, *([] if item is None else [item]))

    def progress(self, step, f, item=None):
        self._add("progress", step, f, *([] if item is None else [item]))

    def info(self, m):
        self._add("info", m)

    def warn(self, m):
        self._add("warn", m)

    def debug(self, m):
        self._add("debug", m)

    def work(self, kind, weights):
        self._add("work", kind, weights)


def _patches(w, spec):
    """(object, attribute, value) of everything the case answers."""
    env = spec.get("env") or {}
    ask = w.ask

    def require(names, **kw):
        return ask("tools.require", dict({"names": list(names)}, **kw))

    def probe(path):
        return fracs(ask("encode.probe", {"path": path}))

    def encode_title(t, info, disc, bps, out, work, two_pass=True, on_progress=None, probes=None,
                     frames=None):
        return ask("encode.encode_title", {"title": t.id, "source": t.source, "info": info, "bps": bps,
                                           "out": out, "two_pass": two_pass, "frames": frames})

    def load_subtitles(path, standard):
        return [subtitles.Cue(**c) for c in ask("subtitles.load_subtitles",
                                                 {"path": path, "standard": standard}) or []]

    def unfit(cues, style, height, width, face=None, position="bottom"):
        return [cues[i] for i in ask("subtitles.unfit", {"cues": cues, "style": style, "height": height,
                                                          "width": width, "position": position}) or []]

    class Renderer:
        def __init__(self, disc, work, font_name, display_width, style):
            ask("subtitles.renderer", {"folder": work, "font": font_name, "width": display_width})
            self.style = style

        @property
        def colours(self):
            return range(ask("subtitles.colours", {}) or 0)

        def stream_xml(self, cues, lang, j, position, color, forced=False):
            return ask("subtitles.stream_xml", {"cues": cues, "lang": lang, "index": j, "position": position,
                                                 "color": color, "forced": forced, "style": self.style})

    def mux_streams(mpg, xmls, folder, standard, log_prefix=None):
        r = ask("subtitles.mux_streams", {"mpg": mpg, "xmls": xmls, "folder": folder, "standard": standard})
        return r[0], r[1]

    class Builder:
        def __init__(self, project, work, reporter=None, font=None):
            a = ask("menu.builder", {"font": font}) or {}
            self.work = os.path.join(work, "menus")
            os.makedirs(self.work, exist_ok=True)
            self._font, self.font_source = a.get("font"), a.get("font_source")

        def font(self):
            return self._font

        def layout(self, m):
            return ask("menu.layout", {"menu": m.id})

        def highlight_canvas(self, geoms):
            return ask("menu.highlight_canvas", {"geoms": geoms})

        def buttons_json(self, assets):
            return ask("menu.buttons_json", {"menu": assets.menu_id, "geoms": assets.buttons,
                                             "normal_png": assets.normal_png})

        def prepare(self, m):
            a = ask("menu.prepare", {"menu": m.id, "work": self.work})
            return SimpleNamespace(buttons=a.get("buttons"), mpg=a.get("mpg"), intro_mpg=a.get("intro_mpg"))

        def encode(self, m, assets, on_progress=None):
            return ask("menu.encode", {"menu": m.id})

        def encode_transition(self, path, out, on_progress=None):
            return ask("menu.encode_transition", {"path": path, "out": out})

    def hd_frame(disc):
        a = ask("bluray.hd_frame", {})
        return SimpleNamespace(height=a["height"], dar=a["dar"])

    def plan(items, capacity, menu_total, rom, bigger=None, max_bps=None):
        return ask("bluray.plan", {"items": items, "capacity": capacity, "menu_seconds": menu_total,
                                   "other_bytes": rom, "bigger": bigger, "max_bps": max_bps})

    def write(project, menu_files, title_files, out_dir, transition_files, layouts, palettes,
              angle_files):
        return ask("videots.write", {"menu_files": menu_files, "title_files": title_files,
                                     "out_dir": out_dir, "transition_files": transition_files,
                                     "layouts": layouts, "palettes": palettes, "angle_files": angle_files})

    def run(cmd, log=None, what=None, **kw):
        return ask("tools.run", {"cmd": cmd, "what": what})

    free = env.get("free")

    def disk_usage(path):
        if free is None:
            raise OSError("no free space known")
        return SimpleNamespace(free=free)

    limit = env.get("limit") or [None, 0]
    return [
        (tools, "require", require),
        (tools, "check_cancelled", lambda: ask("tools.check_cancelled", {})),
        (tools, "has_filter", lambda name: ask("tools.has_filter", {"name": name})),
        (tools, "has_encoder", lambda name: ask("tools.has_encoder", {"name": name})),
        (tools, "iso_tool", lambda preference: tuple(ask("tools.iso_tool", {"preference": preference}))),
        (tools, "run", run),
        (build, "_tool_version", functools.lru_cache(maxsize=None)(
            lambda name: ask("tools.version", {"name": name}))),
        (build, "_code_signature", lambda: env.get("code")),
        (slideshow, "_code", lambda: env.get("slide")),
        (slideshow, "ensure", lambda t, disc, log, reporter=None: ask(
            "slideshow.ensure", {"title": t.id, "source": t.source, "log": log})),
        (encode, "probe", probe),
        (encode, "longest_gop", lambda path: ask("encode.longest_gop", {"path": path})),
        (encode, "audio_rates", lambda path, stream: ask("encode.audio_rates", {"path": path, "stream": stream})),
        (encode, "encode_title", encode_title),
        (encode, "check_end", lambda t, info, out: ask("encode.check_end", {
            "title": t.id, "source": t.source, "info": info, "out": out})),
        (subtitles, "load_subtitles", load_subtitles),
        (subtitles, "unfit", unfit),
        (subtitles, "SubtitleRenderer", Renderer),
        (subtitles, "mux_streams", mux_streams),
        (menu_module, "disc_font", lambda project, text, cue_text="": ask("menu.disc_font", {"cue_text": cue_text})),
        (build, "find_font", lambda explicit, text="": ask("menu.find_font", {"explicit": explicit, "text": text})),
        (build, "check_element_fonts", lambda project, font: ask("menu.check_element_fonts", {"font": font})),
        (build, "link_font", lambda font, folder: ask("menu.link_font", {"font": font, "folder": folder})),
        (build, "menu_checks", lambda project, font=None: tuple(ask("build.menu_checks", {"font": font}) or ([], []))),
        (build, "MenuBuilder", Builder),
        (linkfx, "render", lambda project, m, b, out, font: ask("linkfx.render", {
            "menu": m.id, "button": b.id, "out": out, "font": font})),
        (bluray, "coded_for_fields", lambda path: ask("bluray.coded_for_fields", {"path": path})),
        (bluray, "headers_problem", lambda path, fps, disc=None: ask(
            "bluray.headers_problem", {"path": path, "fps": fps})),
        (bluray, "copy_compliance", lambda src, fps, disc: ask("bluray.copy_compliance", {"info": src, "fps": fps})),
        (bluray, "title_max_bps", lambda t, most: ask("bluray.title_max_bps", {"title": title_state(t)})),
        (bluray, "hardware_blocked", lambda t, disc: ask("bluray.hardware_blocked", {"title": title_state(t)})),
        (bluray, "hd_frame", hd_frame),
        (bluray, "plan", plan),
        # (step 9b, §429: what the Blu-ray build asks)
        (bluray, "hardware_for", lambda t, disc: ask("bluray.hardware_for", {"title": title_state(t)})),
        (bluray, "encode_title", lambda t, info, disc, bps, out, work, fast=False, on_progress=None, probes=None,
         sups=(), popup=None, frames=None, warn=None: ask("bluray.encode_title", {
             "title": t.id, "source": t.source, "info": info, "bps": bps, "out": out, "fast": fast,
             "sups": list(sups), "popup": popup, "frames": frames, "copy": t.bd_copy})),
        (bluray, "check_hardware_output", lambda t, out, disc, bps, **kw: ask(
            "bluray.check_hardware_output", {"title": t.id, "out": out, "bps": bps})),
        (bluray, "picture_count", lambda path: ask("bluray.picture_count", {"path": path})),
        (bluray, "encode_transition", lambda path, info, disc, bps, out, work, fast=False, on_progress=None: ask(
            "bluray.encode_transition", {"path": path, "info": info, "bps": bps, "out": out, "fast": fast})),
        (bluray, "encode_black", lambda fps, tracks, disc, out, work, cap=None, on_progress=None: ask(
            "bluray.encode_black", {"fps": fps, "tracks": tracks, "out": out, "cap": cap})),
        (bdmenu, "encode_menu", lambda project, m, work, font, commands, bps, fast=False, on_progress=None,
         probe=None: ask("bdmenu.encode_menu", {"menu": m.id, "work": work, "font": font, "bps": bps,
                                                 "fast": fast})),
        (bdmenu, "popup_stream", lambda project, m, work, font, commands, rate: ask(
            "bdmenu.popup_stream", {"menu": m.id, "work": work, "font": font, "rate": rate})),
        (build, "bluray_subtitles", lambda project, t, plan, work, reporter: ask(
            "build.bluray_subtitles", {"title": t.id, "work": work})),
        (titlebuttons, "mux", lambda t, mpg, fps, duration, width, height: ask("titlebuttons.mux", {
            "title": t.id, "mpg": mpg, "fps": fps, "duration": duration, "width": width, "height": height})),
        (videots, "write", write),
        (settings, "cache_dir", lambda base: os.path.join(base, ".oncemore-cache")),
        (settings, "cache_limit_bytes", lambda: limit[0]),
        (settings, "cache_limit_gb", lambda: limit[1]),
        (build, "tempfile", SimpleNamespace(mkdtemp=w.mkdtemp, gettempdir=lambda: os.path.join(w.run, "tmp"))),
        (space, "shutil", SimpleNamespace(disk_usage=disk_usage)),
    ]


@contextlib.contextmanager
def patched(items):
    saved = [(o, k, getattr(o, k)) for o, k, _ in items]
    try:
        for o, k, v in items:
            setattr(o, k, v)
        yield
    finally:
        for o, k, v in reversed(saved):
            setattr(o, k, v)


def _op(p, o, rep):
    kind = o["op"]
    if kind == "inspect":
        infos, plan = build.inspect(p, rep, prepare=o.get("prepare", True), bd=o.get("bd", False),
                                    web=o.get("web", False), avchd=o.get("avchd", False),
                                    capacity=o.get("capacity"))
        d = {k: v for k, v in plan.items() if k not in ("_probes", "_cues")}
        d["probes"] = [[k, v] for k, v in plan["_probes"].items()]
        d["cues"] = [[t, j, c] for (t, j), c in plan["_cues"].items()]
        return [infos, d]
    if kind == "build":
        return build.build(p, o["out_dir"], rep, fast=o.get("fast", False), keep_work=o.get("keep_work", False),
                           work=o.get("work"), cache=o.get("cache", True), image_dir=o.get("image_dir"))
    if kind == "build_iso":
        return build.build_iso(p, o["out_iso"], rep, fast=o.get("fast", False),
                               keep_work=o.get("keep_work", False), iso_tool=o.get("iso_tool", "auto"),
                               build_dir=o.get("build_dir"), cache=o.get("cache", True))
    if kind == "transcode":
        return build.transcode(p, rep, title_ids=o.get("title_ids"), fast=o.get("fast", False))
    if kind == "encode_status":
        return build.encode_status(p, fast=o.get("fast", False))
    if kind == "build_bluray":
        return build.build_bluray(p, o["out_dir"], rep, fast=o.get("fast", False), keep_work=o.get("keep_work", False),
                                  work=o.get("work"), cache=o.get("cache", True), image_dir=o.get("image_dir"),
                                  avchd=o.get("avchd", False))
    if kind == "build_avchd":
        return build.build_avchd(p, o["out_dir"], rep, fast=o.get("fast", False),
                                 keep_work=o.get("keep_work", False), cache=o.get("cache", True))
    if kind == "build_bluray_iso":
        return build.build_bluray_iso(p, o["out_iso"], rep, fast=o.get("fast", False),
                                      keep_work=o.get("keep_work", False), build_dir=o.get("build_dir"),
                                      cache=o.get("cache", True))
    if kind == "split":
        with open(o["path"], "w", encoding="utf-8") as f:
            f.write(json.dumps(o["data"]))
        from tests.rust_parity_cli import _real_files
        with _real_files():
            return splitdisc.split(o["path"], into=o.get("into"), texts=o.get("texts"), force=o.get("force", False),
                                   reporter=rep)
    if kind == "script_issues":
        return build.script_issues(p, o.get("bd", False))
    raise ValueError(f"no operation {kind}")


def run_case(spec):
    from tests.rust_parity_cli import _project
    shutil.rmtree(spec["run"], ignore_errors=True)
    shutil.copytree(spec["world"], spec["run"])
    p = _project(spec["data"], spec["facts"])
    if isinstance(p, dict):
        return {"project": p}
    w = World(spec)
    rep = Reporter(w)
    results = []
    with patched(_patches(w, spec)):
        for o in spec.get("ops") or []:
            results.append(outcome(lambda: _op(p, o, rep)))
    out = {"results": results, "calls": w.calls, "titles": plain([title_state(t) for t in p.titles]),
           "files": listing(spec["run"])}
    shutil.rmtree(spec["run"], ignore_errors=True)
    return out


FUNCTIONS8F = {
    "hooks.udfkit.image": lambda root, n, spec: libs.replay_udf(root, n, spec),
    "hooks.dvdcc.captions": lambda root, n, spec: libs.replay_captions(root, n, spec),
    "dvdbuild.run": run_case,
    "bdbuild.run": run_case,
}
