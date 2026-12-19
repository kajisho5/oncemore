"""The parity driver's functions of step 8c (DECISIONS §421): web, scaffold,
testdisc, projecttemplates, clipboard and buildqueue, as the Rust driver
(rust/src/parity8c.rs) runs them.

Each case is (root, world, files, *args). The folder `root` ({impl}: "py"
here, "rs" for Rust) is made with the files; the world (step 7a's,
rust_parity_cli7a) answers the programs, in order, and records how each
was started. "{root}" in the world and the arguments is the folder. What
the modules ask of what the core does not have is given by the case and
recorded in order as events: build.inspect, web.MenuRenderer (menu.
MenuBuilder draws the menus), menu.find_font, the builds a queue runs
(build, web, burn) and the reporter. The result is the function's, the
programs run, the events and the folder left: each entry (a folder, a
link and where it points, a file's size and its text, or its SHA-256 when
it is not UTF-8), the folder as {folder}.
"""

import contextlib
import copy
import datetime
import hashlib
import json
import os
import shutil
import sys
import threading
from types import SimpleNamespace

from oncemore import (build, buildqueue, burn, clipboard, errors, project, projecttemplates, scaffold, slideshow,
                      testdisc, web)

try:
    import rust_parity_cli7a as _w7  # noqa: E402
except ImportError:  # imported as tests.rust_parity_cli8c
    from tests import rust_parity_cli7a as _w7  # noqa: E402

VERSION = "9.9.9"
CREATED = "2026-01-02T03:04:05+00:00"
MTIME_NS = 1_700_000_000_123_456_789


def _rooted(v, root):
    return json.loads(json.dumps(v).replace("{root}", json.dumps(root)[1:-1]))


def _files(root, files):
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    for rel, data in (files or {}).items():
        p = os.path.join(root, rel)
        if data is None:
            os.makedirs(p, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if isinstance(data, dict) and "link" in data:
            os.symlink(data["link"], p)
            continue
        with open(p, "wb") as f:
            if isinstance(data, dict) and "hex" in data:
                f.write(bytes.fromhex(data["hex"]))
            elif isinstance(data, dict):
                f.truncate(data["size"])
            else:
                f.write(data.encode("utf-8"))
        os.utime(p, ns=(MTIME_NS, MTIME_NS))


def _left(root):
    out = []
    for dirpath, dirs, names in os.walk(root):
        for n in sorted(dirs + names):
            p = os.path.join(dirpath, n)
            rel = os.path.relpath(p, root)
            if os.path.islink(p):
                out.append([rel, "link", os.readlink(p)])
            elif os.path.isdir(p):
                out.append([rel, None, None])
            else:
                with open(p, "rb") as f:
                    b = f.read()
                try:
                    text = b.decode("utf-8")
                except UnicodeDecodeError:
                    text = hashlib.sha256(b).hexdigest()
                out.append([rel, len(b), text])
    return sorted(out, key=lambda x: x[0])


def _free(v, root):
    text = json.dumps(v)
    text = text.replace(json.dumps(root)[1:-1], "{folder}")
    text = text.replace(f"{os.getpid()}-{threading.get_ident()}", "{pid}").replace(f".{os.getpid()}.", ".{pid}.")
    return json.loads(text)


@contextlib.contextmanager
def _real_files():
    saved = (project._label_font, slideshow.output_path)
    project._label_font = lambda disc: None
    slideshow.output_path = lambda base, show, disc: (
        f"slideshow:{base}:{len(show.slides)}:{disc.standard}:{disc.aspect}")
    try:
        yield
    finally:
        project._label_font, slideshow.output_path = saved


@contextlib.contextmanager
def _patched(obj, **kw):
    saved = {k: getattr(obj, k) for k in kw}
    for k, v in kw.items():
        setattr(obj, k, v)
    try:
        yield
    finally:
        for k, v in saved.items():
            setattr(obj, k, v)


def _error(spec):
    """The error a case asks a stand-in to raise."""
    cls = spec.get("class", "OncemoreError")
    msg = spec.get("message", "it failed")
    if cls == "ProjectError":
        return errors.ProjectError(msg, issues=spec.get("issues"), code=spec.get("code"), params=spec.get("params"))
    if cls in ("OncemoreError", "ToolFailedError", "Cancelled", "MissingToolsError"):
        return getattr(errors, cls)(msg, code=spec.get("code"), params=spec.get("params"),
                                    details=spec.get("details"))
    return {"ValueError": ValueError, "OSError": OSError}[cls](msg)


class _Reporter:
    def __init__(self, ev):
        self.ev = ev

    def step(self, name, message, item=None):
        self.ev.append(["step", name, message, item])

    def warn(self, message):
        self.ev.append(["warn", message])

    def work(self, name, weights):
        self.ev.append(["work", name, weights])

    def progress(self, name, f, item=None):
        self.ev.append(["progress", name, f, item])

    def __call__(self, name, message):
        self.ev.append(["report", name, message])


def _case(fn):
    def run(root, world, files, *args):
        root = root.replace("{impl}", "py")
        world = _rooted(dict(world, root=root), root)
        args = _rooted(list(args), root)
        _files(root, _rooted(files, root))
        ev = []
        with _w7._world(world) as w, _real_files():
            r = _w7._caught(lambda: fn(w, root, ev, *args))
        return _free({"result": r, "runs": w.runs, "events": ev, "left": _left(root)}, root)
    return run


def _load(root, data):
    """The project `data` written as <root>/p/project.oncemore.json and read
    (its files not checked)."""
    d = os.path.join(root, "p")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, project.PROJECT_FILENAME)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return project.load_project(path, check_files=False)


# -- web ----------------------------------------------------------------------------

def _cue(c):
    from oncemore.subtitles import Cue
    return Cue(c.get("start", 0.0), c.get("end", 0.0), list(c.get("lines") or []), c.get("position"),
               image=c.get("image"))


def _web_pure(w, root, ev, op, data, *a):
    p = _load(root, data) if data is not None else None
    D = p.disc if p else None
    f = {
        "audio_args": lambda: web.audio_args(D),
        "height_for": lambda: web.height_for(D, a[0]),
        "frame_for": lambda: (lambda fr: [fr.width, fr.height, list(fr.fps), fr.aspect, fr.dar])(
            web.frame_for(D, a[0], a[1])),
        "video_args": lambda: web.video_args(a[0], a[1]),
        "vtt_time": lambda: web._vtt_time(a[0]),
        "to_vtt": lambda: web.to_vtt([_cue(c) for c in a[0]], a[1]),
        "chapters_vtt": lambda: web.chapters_vtt(p.titles[a[0]], a[1]),
        "still_keys": lambda: web.still_keys(p.menus[a[0]], a[1], a[2]),
        "transition_file": lambda: web.transition_file(p, p.menus[a[0]].buttons[a[1]]),
        "disc_title": lambda: web.disc_title(D),
        "disc_data": lambda: web.disc_data(p, a[0], a[1], a[2]),
        "meta_text": lambda: web._meta_text(a[0]),
        "ffmetadata": lambda: web.ffmetadata([tuple(c) for c in a[0]], a[1]),
        "title_chapters": lambda: web.title_chapters(p.titles[a[0]], a[1], a[2], a[3]),
        "source_height": lambda: web.source_height(p.titles[a[0]], _w7._fracs(a[1]), _w7._fracs(a[2])),
    }[op]
    return f()


def _inspect(spec, ev):
    def inspect(proj, reporter, bd=False, web=False):
        ev.append(["inspect", bd, web])
        if spec.get("fail"):
            raise _error(spec["fail"])
        plan = dict(spec.get("plan") or {})
        plan["_probes"] = _w7._fracs(plan.get("_probes") or {})
        plan["_cues"] = {(tid, j): [_cue(c) for c in cues] for tid, j, cues in plan.get("_cues") or []}
        plan.setdefault("warnings", [])
        plan.setdefault("_probes", {})
        return _w7._fracs(copy.deepcopy(spec.get("infos") or {})), plan
    return inspect


def _renderer(spec, ev):
    class Renderer:
        def __init__(self, proj, work, out_dir, font, fast, reporter):
            ev.append(["renderer", font, fast])

        def render(self, m):
            ev.append(["render", m.id])
            if m.id in (spec.get("fail") or []):
                raise errors.OncemoreError(f"menu {m.id} failed")
            return copy.deepcopy((spec.get("entries") or {}).get(m.id) or {"image": f"menus/{m.id}.png"})
    return Renderer


def _durations(p, spec):
    """The clips' lengths, as build.inspect sets them."""
    for t in p.titles:
        for c, d in zip(t.clips, (spec or {}).get(t.id) or []):
            c.duration = d


def _web_title(w, root, ev, data, info, out, fast, probes, progress, durations=None):
    p = _load(root, data)
    _durations(p, durations)
    t = p.titles[0]
    os.makedirs(os.path.join(root, "work", "logs"), exist_ok=True)
    rep = _Reporter(ev)
    return web.encode_title(t, _w7._fracs(info), p.disc, os.path.join(root, out), os.path.join(root, "work"), fast, _w7._fracs(probes),
                            (lambda f: rep.progress("encode", f, t.id)) if progress else None)


def _web_clip(w, root, ev, data, path, info, out, fast):
    p = _load(root, data)
    os.makedirs(os.path.join(root, "work", "logs"), exist_ok=True)
    return web.encode_clip(path, _w7._fracs(info), p.disc, os.path.join(root, out), os.path.join(root, "work"), fast)


def _web_build(w, root, ev, data, out, inspect, menus, fast, keep_work):
    p = _load(root, data)
    _durations(p, inspect.get("durations"))
    with _patched(build, inspect=_inspect(inspect, ev)), _patched(web, MenuRenderer=_renderer(menus, ev)):
        return web.build_web(p, os.path.join(root, out), _Reporter(ev), fast=fast, keep_work=keep_work)


def _web_export(w, root, ev, data, out, inspect, joined, title_ids, fast, keep_work):
    p = _load(root, data)
    _durations(p, inspect.get("durations"))
    with _patched(build, inspect=_inspect(inspect, ev)):
        return web.export_mp4(p, os.path.join(root, out), _Reporter(ev), joined=joined, title_ids=title_ids,
                              fast=fast, keep_work=keep_work)


# -- scaffold and testdisc -------------------------------------------------------------

def _find_font(spec, root, ev):
    def find_font(explicit=None, text=""):
        ev.append(["find_font", text])
        bad = [c for c in text if c in spec.get("bad", "")]
        if spec.get("none"):
            raise errors.OncemoreError("no usable font found")
        if bad:
            raise errors.OncemoreError(f"no font draws {bad[0]}")
        return os.path.join(root, spec.get("font", "fonts/menu.ttf"))
    return find_font


def _scaffold_init(w, root, ev, fonts, target, standard, aspect, force, report):
    with _patched(scaffold, find_font=_find_font(fonts, root, ev)):
        return scaffold.init(os.path.join(root, target), standard, aspect, force,
                             _Reporter(ev) if report else None)


def _testdisc_init(w, root, ev, fonts, target, fmt, standard, aspect, force, report):
    with _patched(testdisc, find_font=_find_font(fonts, root, ev), __version__=VERSION):
        return testdisc.init(os.path.join(root, target), fmt, standard, aspect, force,
                             _Reporter(ev) if report else None)


def _pure(kind, *a):
    f = {"scaffold.sample_project": lambda: scaffold.sample_project(*a),
         "testdisc.title_buttons": lambda: testdisc.title_buttons(*a),
         "testdisc.test_project": lambda: testdisc.test_project(*a),
         "testdisc.checklist": lambda: testdisc.checklist(*a),
         "clipboard.read": lambda: clipboard.read(a[0]),
         "buildqueue.output_of": lambda: buildqueue.output_of(a[0])}[kind]
    with _patched(testdisc, __version__=VERSION):
        return _w7._caught(f)


# -- projecttemplates and clipboard ---------------------------------------------------------

class _Now:
    @staticmethod
    def now():
        return SimpleNamespace(astimezone=lambda: SimpleNamespace(isoformat=lambda timespec=None: CREATED))


def _set(s):
    return [sorted(x for x in s if isinstance(x, str)), sorted(repr(x) for x in s if not isinstance(x, str))]


def _templates(w, root, ev, ops, minor=None):
    P = projecttemplates
    out = []
    J = lambda rel: os.path.join(root, rel)  # noqa: E731
    with _patched(P, datetime=SimpleNamespace(datetime=_Now), __version__=VERSION):
        for op, *a in ops:
            f = {"list": lambda: P.list_templates(),
                 "save": lambda: P.save(a[0], a[1], J(a[2])),
                 "rename": lambda: P.rename(a[0], a[1]),
                 "delete": lambda: P.delete(a[0]),
                 "asset": lambda: P._asset(a[0], a[1]),
                 "slots": lambda: P.slots(a[0]),
                 "new": lambda: P.new(a[0], J(a[1]), a[2]),
                 "import": lambda: P.import_parts(a[0], a[1], J(a[2]), a[3], a[4], a[5], a[6]),
                 "structure": lambda: P.structure(a[0]),
                 "recordings": lambda: sorted(P._recordings(a[0])),
                 "slug": lambda: P._slug(a[0]),
                 "free_id": lambda: P._free_id(a[0], set(a[1])),
                 "relink": lambda: P._relink(a[0], dict(a[1])),
                 "taken": lambda: _set(P.taken_menu_ids(a[0])),
                 "made": lambda: sorted(P._made_menus(a[0], J(a[1]))),
                 "manifest": lambda: P._manifest(a[0]),
                 "project": lambda: P._project(a[0])}[op]
            out.append(_w7._caught(f))
    return out


def _paste(w, root, ev, payload, data, rel, menu_id, page, write):
    return clipboard.paste(payload, data, os.path.join(root, rel), menu_id, page, write)


def _clip_free(want, taken, stem):
    return _w7._caught(lambda: clipboard._free(want, set(taken), stem))


# -- buildqueue -------------------------------------------------------------------------------

def _builds(spec, root, ev):
    answers = list(spec.get("answers") or [])

    def one(name):
        def call(*a, **kw):
            rec = [name] + [x for x in a if isinstance(x, (str, int, float, type(None)))]
            rec.append({k: v for k, v in sorted(kw.items())})
            ev.append(rec)
            ans = answers.pop(0) if answers else {}
            if "error" in ans:
                raise _error(ans["error"])
            return copy.deepcopy(ans.get("ok", {"done": name}))
        return call
    return one


def _queue(w, root, ev, projects, kind, fmt, fast, cache, builds):
    one = _builds(builds, root, ev)
    rep = _Reporter(ev)
    with _patched(build, build=one("build"), build_iso=one("build_iso"), build_bluray=one("build_bluray"),
                  build_bluray_iso=one("build_bluray_iso")), \
            _patched(web, build_web=one("build_web"), export_mp4=one("export_mp4")), \
            _patched(burn, burn=one("burn")):
        return buildqueue.run([os.path.join(root, p) for p in projects], rep, kind, fmt, fast, cache)


def _queue_output(w, root, ev, data, kind, fmt, fast, cache, device, joined, builds):
    p = _load(root, data)
    one = _builds(builds, root, ev)
    with _patched(build, build=one("build"), build_iso=one("build_iso"), build_bluray=one("build_bluray"),
                  build_bluray_iso=one("build_bluray_iso")), \
            _patched(web, build_web=one("build_web"), export_mp4=one("export_mp4")), \
            _patched(burn, burn=one("burn")):
        return buildqueue.build_output(p, kind, fmt, _Reporter(ev), fast=fast, cache=cache, device=device,
                                       joined=joined)


def _queue_dir(w, root, ev, base, disc):
    return buildqueue.output_dir(os.path.join(root, base), disc)


def _queue_name(w, root, ev, data):
    return project.output_name(_load(root, data).disc)


FUNCTIONS8C = {
    "web.pure": _case(_web_pure),
    "web.encode_title": _case(_web_title),
    "web.encode_clip": _case(_web_clip),
    "web.build_web": _case(_web_build),
    "web.export_mp4": _case(_web_export),
    "scaffold.sample_project": lambda *a: _pure("scaffold.sample_project", *a),
    "scaffold.init": _case(_scaffold_init),
    "testdisc.title_buttons": lambda *a: _pure("testdisc.title_buttons", *a),
    "testdisc.test_project": lambda *a: _pure("testdisc.test_project", *a),
    "testdisc.checklist": lambda *a: _pure("testdisc.checklist", *a),
    "testdisc.init": _case(_testdisc_init),
    "projecttemplates.run": _case(_templates),
    "clipboard.read": lambda *a: _pure("clipboard.read", *a),
    "clipboard.free": _clip_free,
    "clipboard.paste": _case(_paste),
    "buildqueue.run": _case(_queue),
    "buildqueue.build_output": _case(_queue_output),
    "buildqueue.output_dir": _case(_queue_dir),
    "buildqueue.output_name": _case(_queue_name),
    "buildqueue.output_of": lambda *a: _pure("buildqueue.output_of", *a),
}
