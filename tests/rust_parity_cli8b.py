"""The parity driver's functions of step 8b (DECISIONS §420): oncemore.bluray
and oncemore.burn, as the Rust driver (rust/src/parity8b.rs) runs them.

Programs are never run: a case that runs one has a world (step 7a's,
tests/rust_parity_cli7a.py) that records each command line and gives the
case's answer. burn's own reading of the computer is the case's too: which
writer devices are there, a clock that moves a step at each reading, the
pause between tries for a blank disc (recorded, the clock moved by it),
threads that run at once in order and timers that never fire.
"""

import contextlib
import hashlib
import os
import threading
from types import SimpleNamespace

from oncemore import bluray, burn, h264disc, project, tools
from oncemore._vendor.bdmvkit.nav import Piece

try:
    import rust_parity_cli7a as w7  # noqa: E402
except ImportError:  # imported as tests.rust_parity_cli8b
    from tests import rust_parity_cli7a as w7  # noqa: E402

from tests.rust_parity_libs import enc_program  # noqa: E402

_caught, _plain = w7._caught, w7._plain


def _cli():
    try:
        import rust_parity_cli as cli
    except ImportError:
        from tests import rust_parity_cli as cli
    return cli


# -- what the cases give -------------------------------------------------------------

def _disc(d):
    """A project.Disc's parts the Blu-ray build reads."""
    return SimpleNamespace(standard=d.get("standard", "NTSC"), fps=tuple(d.get("fps", [30000, 1001])),
                           bluray_video=d.get("bluray_video", "1080"), bluray_quality=d.get("bluray_quality", 19),
                           bluray_hardware=d.get("bluray_hardware", False),
                           bluray_end_black=d.get("bluray_end_black", 8))


def _video(v):
    return SimpleNamespace(bluray_video=v)


def _title(d):
    d = dict(d)
    d.setdefault("id", "t1")
    d.setdefault("name", "Title")
    d.setdefault("source", "/m/a.mp4")
    d.setdefault("chapters", [])
    d["clips"] = [project.Clip(**c) for c in d.get("clips", [])]
    d["audio_tracks"] = [project.AudioTrack(**a) for a in d.get("audio_tracks", [])]
    d["subtitles"] = [project.SubtitleTrack(**{"file": "s.srt", **s}) for s in d.get("subtitles", [])]
    if d.get("slideshow") is not None:
        d["slideshow"] = SimpleNamespace(**d["slideshow"])
    return project.Title(**d)


def _write_blobs(root, blobs):
    """Files of bytes: {"size"}, then each [offset, hex] written at its place."""
    for rel, spec in (blobs or {}).items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.truncate(spec.get("size", 0))
            for at, hx in spec.get("parts", []):
                f.seek(at)
                f.write(bytes.fromhex(hx))


def _digests(root):
    out = []
    for dirpath, _, names in os.walk(root):
        for n in names:
            p = os.path.join(dirpath, n)
            with open(p, "rb") as f:
                out.append([os.path.relpath(p, root), hashlib.sha256(f.read()).hexdigest()])
    return sorted(out)


# -- bluray ---------------------------------------------------------------------------

def _rewrite(path, fps, fields, level, chunk):
    """h264disc's Rewriter on the BDAV stream in `path` (§478)."""
    import io
    out, pictures = io.BytesIO(), h264disc.Pictures(tuple(fps), fields, level)
    with open(path, "rb") as f:
        h264disc.Rewriter(pictures)(f, out, chunk)
    return {"sha256": hashlib.sha256(out.getvalue()).hexdigest(), "size": out.tell(), "late": pictures.late}


def _drop_nulls(hx, chunk):
    import io
    out = io.BytesIO()
    bluray.drop_nulls(io.BytesIO(bytes.fromhex(hx)), out, chunk)
    return out.getvalue().hex()


def _bluray_one(name, a):
    T, D, V, I = _title, _disc, _video, w7._fracs
    f = {
        "frame_size": lambda: bluray.frame_size(V(a[0])),
        "bd_fps": lambda: bluray.bd_fps(tuple(a[0]), V(a[1])),
        "bd_format": lambda: bluray.bd_format(tuple(a[0]), V(a[1])),
        "interlaced_format": lambda: bluray.interlaced_format(tuple(a[0]), V(a[1])),
        "hd_frame": lambda: (lambda h: [h.standard, list(h.fps), h.width, h.height, h.aspect, h.matrix, h.dar])(
            bluray.hd_frame(D(a[0]), None if a[1] is None else tuple(a[1]))),
        "plan": lambda: bluray.plan([tuple(x) for x in a[0]], a[1], a[2], a[3], a[4], a[5]),
        "sps_frame_mbs_only": lambda: bluray.sps_frame_mbs_only(bytes.fromhex(a[0])),
        "copy_compliance": lambda: bluray.copy_compliance(I(a[0]), tuple(a[1]), V(a[2])),
        "audio_codec_args": lambda: bluray.audio_codec_args(T(a[0]), a[1]),
        "m2ts_args": lambda: bluray.m2ts_args(a[0]),
        "drop_nulls": lambda: _drop_nulls(a[0], a[1]),
        "why_not": lambda: h264disc.why_not(bytes.fromhex(a[0]), tuple(a[1]), a[2]),
        "rewrite": lambda: _rewrite(*a),
        "key_times": lambda: bluray.key_times(a[0], tuple(a[1])),
        "picture_mode": lambda: bluray.picture_mode(T(a[0]), D(a[1])),
        "stream_video_args": lambda: bluray.stream_video_args(tuple(a[0]), a[1], a[2], a[3], V(a[4]), a[5], a[6],
                                                                a[7]),
        "video_args": lambda: bluray.video_args(T(a[0]), D(a[1]), a[2], a[3]),
        "hardware_blocked": lambda: bluray.hardware_blocked(T(a[0]), D(a[1])),
        "hardware_video_args": lambda: bluray.hardware_video_args(T(a[0]), D(a[1]), a[2]),
        "hardware_problems": lambda: bluray.hardware_problems(I(a[0]), a[1], a[2], tuple(a[3]), V(a[4])),
        "audio_streams": lambda: bluray.audio_streams(T(a[0])),
        "title_max_bps": lambda: bluray.title_max_bps(T(a[0]), a[1]),
        "dts_hd": lambda: bluray.dts_hd(T(a[0]), a[1]),
        "title_fps": lambda: bluray.title_fps(T(a[0]), D(a[1])),
    }[name]
    return _caught(f)


def _bluray_calls(minor, calls):
    # (minor: the Python whose sum() the Rust side follows, 3.12's compensated)
    return [_bluray_one(c[0], c[1:]) for c in calls]


def _bluray_world(w, name, *a):
    T, D, I = _title, _disc, w7._fracs
    side = {}

    def progress():
        side["progress"] = []
        return side["progress"].append
    f = {
        "coded_for_fields": lambda: bluray.coded_for_fields(a[0]),
        "idr_slices": lambda: bluray.idr_slices(a[0]),
        "picture_count": lambda: bluray.picture_count(a[0]),
        "hardware_for": lambda: bluray.hardware_for(T(a[0]), D(a[1])),
        "check_hardware_output": lambda: bluray.check_hardware_output(
            T(a[0]), a[1], D(a[2]), a[3], probe=None if a[4] is None else (lambda p: I(a[4])), gop=a[5],
            slices=a[6]),
        "encode_title": lambda: bluray.encode_title(
            T(a[0]), I(a[1]), D(a[2]), a[3], a[4], a[5], fast=a[6], on_progress=progress() if a[7] else None,
            probes=I(a[8]), sups=tuple(a[9]), popup=a[10], frames=a[11]),
        "encode_transition": lambda: bluray.encode_transition(
            a[0], I(a[1]), D(a[2]), a[3], a[4], a[5], fast=a[6], on_progress=progress() if a[7] else None),
        "encode_black": lambda: bluray.encode_black(
            tuple(a[0]), a[1], D(a[2]), a[3], a[4], a[5], progress() if a[7] else None),
    }[name]
    return {"result": _caught(f), **side}


def _with_extras(p, extras):
    for t in p.titles:
        for k, v in (extras or {}).get(t.id, {}).items():
            setattr(t, k, v)
    return p


def _parts(parts):
    parts = parts or {}
    return (parts.get("clips"), parts.get("menus"), tuple(parts.get("popups", [])), parts.get("transitions"),
            parts.get("angles"), parts.get("tails"))


def _built(f):
    def run(data, facts, extras, *args):
        p = _cli()._project(data, facts)
        if isinstance(p, dict):
            return p
        return f(_with_extras(p, extras), *args)
    return run


def _program(p, parts):
    return _caught(lambda: enc_program(None, bluray.program(p, *_parts(parts))))


def _no_angles(p):
    return [[[b.id, b.action] for b in bluray.no_angles(m)] for m in p.menus]


def _piece(d):
    d = dict(d)
    d["audio"] = [tuple(x) for x in d.get("audio", [])]
    if isinstance(d.get("still"), list):
        d["still"] = tuple(d["still"])
    return Piece(**d)


def _nav(p, op, *a):
    def run():
        if op == "disc_titles":
            titles, numbers = bluray.disc_titles(p)
            return [[list(t) for t in titles], numbers]
        if op == "black":
            return [_plain(bluray.black_titles(p)), bluray.black_bytes(p, a[0])]
        if op == "navigation":
            menus = None if a[0] is None else {k: tuple(v) for k, v in a[0].items()}
            objects, first, top = bluray.navigation(p, menus)
            return [[[c.hex() for c in o] for o in objects], first, top]
        pieces = {k: _piece(v) for k, v in a[2].items()}
        items, marks = bluray.playlist_items(p, a[0], a[1], pieces)
        return [_plain(items), _plain(marks)]
    return _caught(run)


def _write_bdmv(root, blobs, data, facts, extras, parts, move_out):
    """write_bdmv into {root}/out of the case's clips; the files it made (and
    the clips left)."""
    import shutil
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    _write_blobs(root, blobs)
    p = _cli()._project(data, facts)
    if isinstance(p, dict):
        return p
    _with_extras(p, extras)

    def at(v):
        return v if v is None or os.path.isabs(v) else os.path.join(root, v)
    clips, menus, popups, transitions, angles, tails = _parts(parts)
    clips = {k: at(v) for k, v in (clips or {}).items()}
    menus = {k: dict(v, m2ts=at(v.get("m2ts"))) for k, v in (menus or {}).items()}
    transitions = {k: at(v) for k, v in (transitions or {}).items()}
    angles = {k: [at(x) for x in v] for k, v in (angles or {}).items()}
    tails = {k: at(v) for k, v in (tails or {}).items()}
    r = _caught(lambda: bluray.write_bdmv(p, clips, os.path.join(root, move_out), menus, popups, transitions,
                                          angles, tails))
    return w7._free({"result": r, "files": _digests(root)}, root)


def _scan(root, blobs, path, pid):
    import shutil
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    _write_blobs(root, blobs)
    r = _caught(lambda: (lambda s: [s.packets, s.first_pts, s.end_pts, s.pcr_pid, [list(e) for e in s.entries]])(
        bluray.scan_m2ts(os.path.join(root, path), pid)))
    return w7._free(r, root)


# -- burn -----------------------------------------------------------------------------

class _Rep:
    def __init__(self):
        self.said = []

    def warn(self, message):
        self.said.append(["warn", message])

    def step(self, step, message, item=None):
        self.said.append(["step", step, message, item])

    def progress(self, step, fraction, item=None, detail=None):
        self.said.append(["progress", step, fraction, item, detail])


def _burn_one(name, a):
    return _caught({
        "check_speed": lambda: burn.check_speed(a[0]),
        "parse_hdiutil_list": lambda: burn.parse_hdiutil_list(a[0]),
        "mac_device": lambda: burn.mac_device(a[0], a[1]),
        "failure_hint": lambda: list(burn.failure_hint(a[0], a[1])),
        "progress_of": lambda: burn.progress_of(a[0]),
        "detail_of": lambda: burn.detail_of(a[0]),
        "verifies": lambda: burn.verifies(a[0]),
    }[name])


def _burn_calls(calls):
    return [_burn_one(c[0], c[1:]) for c in calls]


class _Timer:
    """threading.Timer that never fires (real time is not part of a case)."""

    def __init__(self, *a, **k):
        self.daemon = False

    def start(self):
        pass

    def cancel(self):
        pass

    def is_alive(self):
        return True


class _Thread:
    """threading.Thread run at once, in order."""

    def __init__(self, target, args=(), daemon=None):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)

    def is_alive(self):
        return False

    def join(self, timeout=None):
        pass


@contextlib.contextmanager
def _sys(w, spec):
    spec = spec or {}
    there = set(spec.get("devices", []))
    clock = {"now": float(spec.get("clock", [0.0, 0.0])[0]), "step": float(spec.get("clock", [0.0, 0.0])[1])}
    paused = []

    def monotonic():
        v = clock["now"]
        clock["now"] += clock["step"]
        return v

    def pause(seconds):
        paused.append(seconds)
        clock["now"] += seconds

    class Path:
        def exists(self, p):
            return p in there if p in burn.DEVICES else os.path.exists(p)

        def __getattr__(self, n):
            return getattr(os.path, n)

    class Os:
        path = Path()

        def __getattr__(self, n):
            return getattr(os, n)
    saved = (burn.os, burn.time, burn.later, burn.threading, burn.sys)
    burn.os, burn.time = Os(), SimpleNamespace(monotonic=monotonic)
    burn.later = SimpleNamespace(pause=pause)
    burn.threading = SimpleNamespace(Timer=_Timer, Thread=_Thread, Lock=threading.Lock)
    burn.sys = SimpleNamespace(platform=w.spec.get("platform", "linux"))
    try:
        yield paused
    finally:
        burn.os, burn.time, burn.later, burn.threading, burn.sys = saved


def _burn_world(w, blobs, sysspec, name, *a):
    _write_blobs(w.root, blobs)
    rep = _Rep()
    with _sys(w, sysspec) as paused:
        def run():
            if name == "command":
                return burn.command(a[0], a[1], a[2], a[3], a[4])
            if name == "drives":
                return burn.drives(a[0])
            if name == "image_kind":
                return burn.image_kind(a[0])
            if name == "image_info":
                return burn.image_info(a[0])
            if name == "check_size":
                return burn.check_size(a[0], a[1], rep if a[2] else None)
            if name == "find_layer_break":
                return burn.find_layer_break(a[0], rep if a[1] else None)
            kw = dict(a[1])
            if name == "burn":
                return burn.burn(a[0], rep, **kw)
            return burn.burn_many(a[0], rep, a[2], **kw)
        if (sysspec or {}).get("cancelled"):
            tok = tools.CancelToken()
            tok.cancel()
            with tools.cancellable(tok):
                r = _caught(run)
        else:
            r = _caught(run)
    return {"result": r, "said": rep.said, "paused": paused}


FUNCTIONS8B = {
    "bluray.calls": _bluray_calls,
    "bluray.world": w7._on_world(_bluray_world),
    "bluray.program": _built(_program),
    "bluray.no_angles": _built(_no_angles),
    "bluray.nav": _built(_nav),
    "bluray.write_bdmv": _write_bdmv,
    "bluray.scan_m2ts": _scan,
    "burn.calls": _burn_calls,
    "burn.world": w7._on_world(_burn_world),
}
