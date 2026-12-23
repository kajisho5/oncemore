"""The parity driver's functions of step 7a (DECISIONS §413): tools, settings,
captions, encode, later, contract and silencechapters, as the Rust driver
(rust/src/parity7a.rs) runs them.

A case that touches the computer is given a world: its folder, its
environment variables, sys.platform, the files and programs that are there
(os.path.isfile, os.access, shutil.which), and the answers of the programs
it runs, in order. subprocess.Popen is replaced for the case by a program
that records how it was started (its command line, folder, changed
variables, streams, text mode and time limit) and gives the case's answer
(exit status, output, a file written, a time limit passed, a program not
there). Real time is not part of a case: a stalled ffmpeg (run_ffmpeg's
watchdog) and tools' watched time limits are not compared, and a named pipe
(encode._through) is never made (the .part file is).
"""

import contextlib
import fractions
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

from oncemore import captions, contract, encode, errors, later, project, settings, silencechapters, tools

MTIME_NS = 1_700_000_000_123_456_789


def _oerr(e):
    return {"class": type(e).__name__, "message": str(e), "hint": e.hint, "code": e.code,
            "params": e.params, "details": e.details, "issues": getattr(e, "issues", None)}


def _plain(v):
    """A result as JSON: Fractions as {"$frac": [n, d]}, tuples as lists."""
    if isinstance(v, fractions.Fraction):
        return {"$frac": [v.numerator, v.denominator]}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    return v


def _fracs(v):
    """{"$frac": [n, d]} in a case as Fraction(n, d)."""
    if isinstance(v, dict):
        if set(v) == {"$frac"}:
            return fractions.Fraction(*v["$frac"])
        return {k: _fracs(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_fracs(x) for x in v]
    return v


def _caught(f):
    try:
        return {"ok": _plain(f())}
    except errors.OncemoreError as e:
        return {"error": _oerr(e)}
    except Exception as e:
        return {"raise": type(e).__name__, "message": str(e)}


def _write_files(root, files):
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    for rel, data in (files or {}).items():
        p = os.path.join(root, rel)
        if data is None:
            os.makedirs(p, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            if isinstance(data, dict):
                f.write(bytes.fromhex(data.get("hex", "")))
                f.truncate(data.get("size"))
            else:
                f.write(data.encode("utf-8"))
        os.utime(p, ns=(MTIME_NS, MTIME_NS))


def _listing(root):
    """Every file (its size, and its text when it is short UTF-8) and folder
    under root, sorted."""
    out = []
    for dirpath, dirs, names in os.walk(root):
        for d in dirs:
            out.append([os.path.relpath(os.path.join(dirpath, d), root), None, None])
        for n in names:
            p = os.path.join(dirpath, n)
            size = os.path.getsize(p)
            text = None
            if size <= 4096:
                with open(p, "rb") as f:
                    try:
                        text = f.read().decode("utf-8")
                    except UnicodeDecodeError:
                        text = None
            out.append([os.path.relpath(p, root), size, text])
    return sorted(out, key=lambda x: x[0])


def _free(v, root):
    text = json.dumps(v)
    text = text.replace(json.dumps(root)[1:-1], "{folder}")
    return json.loads(text)


# -- the world ---------------------------------------------------------------------

def _io(v):
    if v is None:
        return "inherit"
    if v is subprocess.PIPE:
        return "pipe"
    if v is subprocess.DEVNULL:
        return "devnull"
    if v is subprocess.STDOUT:
        return "stdout"
    return {"file": getattr(v, "name", "?")}


class _World:
    def __init__(self, spec):
        self.spec = spec
        self.root = spec["root"]
        self.answers = list(spec.get("answers") or [])
        self.runs = []
        self.n = 0
        self.now = float(spec.get("clock", 0.0))

    def answer(self):
        return self.answers.pop(0) if self.answers else {}

    def env(self):
        env = {"HOME": os.path.join(self.root, "home"), "ONCEMORE_CONFIG": os.path.join(self.root, "config"),
               "PATH": "/usr/bin:/bin"}
        for k, v in (self.spec.get("env") or {}).items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = v
        return env

    def isfile(self, p):
        return p in (self.spec.get("files") or []) or os.path.isfile(p)

    def access(self, p, mode):
        if mode == os.X_OK:
            return p in (self.spec.get("exec") or [])
        if mode == os.W_OK:
            return p in (self.spec.get("writable") or [])
        return os.access(p, mode)


def _proc_class(w):
    class Proc:
        pid = 2 ** 31 - 1

        def __init__(self, args, bufsize=-1, executable=None, stdin=None, stdout=None, stderr=None,
                     preexec_fn=None, close_fds=True, shell=False, cwd=None, env=None,
                     universal_newlines=None, startupinfo=None, creationflags=0, restore_signals=True,
                     start_new_session=False, pass_fds=(), *, encoding=None, errors=None, text=None, **kw):
            self.args = args
            if None in args:  # as Popen refuses a program not found (step 8b, DECISIONS §420)
                raise TypeError("expected str, bytes or os.PathLike object, not NoneType")
            cmd = [str(c) for c in args]
            text = bool(text or universal_newlines or encoding or errors)
            rec = {"cmd": cmd, "cwd": cwd,
                   "env": None if env is None else sorted([k, v] for k, v in env.items() if os.environ.get(k) != v),
                   "stdin": _io(stdin), "stdout": _io(stdout), "stderr": _io(stderr), "text": text,
                   "timeout": None}
            w.runs.append(rec)
            self.rec, self.waited = rec, False
            a = w.answer()
            if cwd is not None and not os.path.isdir(cwd):
                raise FileNotFoundError(2, "No such file or directory", cwd)
            if a.get("missing"):
                raise FileNotFoundError(2, "No such file or directory", cmd[0])
            # a relative output with no folder to put it in is not written:
            # the case runs in the repository's folder (both sides)
            if "write" in a and (os.path.isabs(cmd[-1]) or cwd):
                p = cmd[-1] if os.path.isabs(cmd[-1]) else os.path.join(cwd, cmd[-1])
                try:
                    with open(p, "wb") as f:
                        if isinstance(a["write"], dict):
                            f.truncate(a["write"]["size"])
                        else:
                            f.write(a["write"].encode("utf-8"))
                except OSError:
                    pass
            out = a.get("out", "").encode("utf-8")
            if "out_f32" in a:
                out = struct.pack(f"<{len(a['out_f32'])}f", *a["out_f32"])
            if "out_hex" in a:  # (bytes, step 8b: an H.264 stream; DECISIONS §420)
                out = bytes.fromhex(a["out_hex"])
            err = a.get("err", "").encode("utf-8")
            if stderr is subprocess.STDOUT:
                out, err = out + err, b""
            self.rc, self.timed, self.text, self.errors = a.get("rc", 0), a.get("timeout", False), text, errors
            for dest, data in ((stdout, out), (stderr, err)):
                if dest is not None and hasattr(dest, "write"):
                    dest.write(data.decode("utf-8", "replace") if isinstance(dest, io.TextIOBase) else data)
            self.out = out if stdout is subprocess.PIPE else None
            self.err = err if stderr is subprocess.PIPE else None
            self.stdout = None
            if self.out is not None:
                self.stdout = (io.TextIOWrapper(io.BytesIO(self.out), encoding="utf-8", errors=errors or "strict")
                               if text else io.BytesIO(self.out))
            self.stderr = None
            self.returncode = None

        def _first(self, timeout):
            if not self.waited:
                self.waited = True
                self.rec["timeout"] = timeout
            if self.timed and timeout is not None and self.returncode is None:
                raise subprocess.TimeoutExpired(self.args, timeout)
            if self.returncode is None:
                self.returncode = self.rc

        def _value(self, data):
            if data is None or not self.text:
                return data
            return data.decode("utf-8", self.errors or "strict").replace("\r\n", "\n").replace("\r", "\n")

        def communicate(self, input=None, timeout=None):
            self._first(timeout)
            return self._value(self.out), self._value(self.err)

        def wait(self, timeout=None):
            self._first(timeout)
            return self.returncode

        def poll(self):
            if self.returncode is None and not self.timed:
                self.returncode = self.rc
            return self.returncode

        def kill(self):
            if self.returncode is None:
                self.returncode = -9

        def terminate(self):
            if self.returncode is None:
                self.returncode = -15

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            if self.stdout:
                self.stdout.close()
            self.wait()
    return Proc


class _PathProxy:
    def __init__(self, w):
        self.w = w

    def isfile(self, p):
        return self.w.isfile(p)

    def __getattr__(self, name):
        return getattr(os.path, name)


class _OsProxy:
    def __init__(self, w):
        self.path = _PathProxy(w)
        self.access = w.access

    def __getattr__(self, name):
        return getattr(os, name)


@contextlib.contextmanager
def _world(spec):
    w = _World(spec)
    os.makedirs(w.root, exist_ok=True)
    saved_env = dict(os.environ)
    saved = (subprocess.Popen, tools.os, tools.shutil, tools.sys, tools.platform, tools.time, tools._BUNDLED_DIR,
             settings.os, settings.sys, tempfile.mkdtemp, getattr(os, "mkfifo", None))
    uname = spec.get("uname") or ["Linux", "6.1", "x86_64", "3.11.9"]
    which = spec.get("which") or {}

    def mkdtemp(suffix=None, prefix=None, dir=None):
        w.n += 1
        p = os.path.join(w.root, f"{prefix or 'tmp'}{w.n}")
        os.mkdir(p)
        return p

    def mkfifo(*a, **k):
        raise OSError(1, "Operation not permitted")

    def monotonic():
        return w.now

    try:
        os.environ.clear()
        os.environ.update(w.env())
        subprocess.Popen = _proc_class(w)
        tools.os = settings.os = _OsProxy(w)
        tools.shutil = SimpleNamespace(which=lambda name, *a, **k: which.get(name))
        tools.sys = settings.sys = SimpleNamespace(platform=spec.get("platform", "linux"))
        tools.platform = SimpleNamespace(system=lambda: uname[0], release=lambda: uname[1],
                                         machine=lambda: uname[2], python_version=lambda: uname[3])
        tools.time = SimpleNamespace(monotonic=monotonic, sleep=time.sleep)
        tools._BUNDLED_DIR = spec.get("bundled", "/Applications/Oncemore.app/Contents/Resources/ffmpeg")
        tempfile.mkdtemp = mkdtemp
        os.mkfifo = mkfifo
        tools.reset_cache()
        encode._LOUDNESS.clear()
        encode._RATES.clear()
        yield w
    finally:
        (subprocess.Popen, tools.os, tools.shutil, tools.sys, tools.platform, tools.time, tools._BUNDLED_DIR,
         settings.os, settings.sys, tempfile.mkdtemp, mkfifo_saved) = saved
        if mkfifo_saved is not None:
            os.mkfifo = mkfifo_saved
        os.environ.clear()
        os.environ.update(saved_env)
        tools.reset_cache()


def _on_world(f):
    """A function of a world: the case is (world, files, *args); the result,
    the programs run, and the folder afterwards."""
    def run(spec, files, *args):
        _write_files(spec["root"], files)
        with _world(spec) as w:
            r = f(w, *args)
        out = {"result": r, "runs": w.runs, "files": _listing(spec["root"])}
        return _free(out, spec["root"])
    return run


# -- tools ---------------------------------------------------------------------------

def _tools_one(w, name, args):
    if name == "os_failure":
        e = tools.os_failure(OSError(args[0], os.strerror(args[0]) if args[0] else "x", args[1]))
        return None if e is None else _oerr(e)
    if name == "failed":
        return _oerr(tools.failed(*args))
    if name == "quote":
        return tools._q(args[0])
    if name == "require":
        return tools.require(args[0], need_drawtext=args[1], need_iso=args[2], iso_preference=args[3])
    return getattr(tools, name)(*args)


def _tools_calls(w, calls):
    return [_caught(lambda c=c: _tools_one(w, c[0], c[1:])) for c in calls]


def _tools_run(w, cmd, opts, token):
    got = []
    kw = {k: opts[k] for k in ("cwd", "env", "log", "what", "timeout") if k in opts}
    for k in ("stdin", "stdout"):
        if opts.get(k) == "devnull":
            kw[k] = subprocess.DEVNULL
    if opts.get("on_output"):
        kw["on_output"] = got.append

    def go():
        p = tools.run(cmd, **kw)
        if isinstance(p, subprocess.CompletedProcess):
            return {"returncode": p.returncode,
                    "stdout": None if p.stdout is None else p.stdout.decode("utf-8", "replace"),
                    "stderr": None if p.stderr is None else p.stderr.decode("utf-8", "replace")}
        return {"returncode": p.returncode, "stdout": None, "stderr": None}
    if token:
        tok = tools.CancelToken()
        if token == "cancelled":
            tok.cancel()
        with tools.cancellable(tok):
            r = _caught(go)
    else:
        r = _caught(go)
    return {"run": r, "output": got}


def _tools_token(ops, low):
    now = [0.0]
    saved = tools.time
    tools.time = SimpleNamespace(monotonic=lambda: now[0], sleep=time.sleep)
    out = []
    try:
        tok = tools.CancelToken(low)
        held = []
        for op in ops:
            k = op[0]

            def one(k=k, op=op):
                if k == "at":
                    now[0] = op[1]
                    return None
                if k == "clock":
                    return tok.clock(op[1] if len(op) > 1 else None)
                if k in ("pause", "resume", "cancel", "check"):
                    return getattr(tok, k)()
                if k == "set_low":
                    return tok.set_low(op[1])
                if k in ("paused", "pausable", "low", "cancelled"):
                    return getattr(tok, k)
                if k == "check_cancelled":
                    with tools.cancellable(tok):
                        return tools.check_cancelled()
                if k == "outside":
                    return [tools.current_token() is None, tools.check_cancelled()]
                if k == "enter":
                    cm = tok.unpausable()
                    cm.__enter__()
                    held.append(cm)
                    return None
                if k == "exit":
                    held.pop().__exit__(None, None, None)
                    return None
                raise ValueError(k)
            out.append(_caught(one))
    finally:
        tools.time = saved
    return out


# -- settings --------------------------------------------------------------------------

def _settings_one(name, args):
    if name == "pref_value_ok":
        return settings._pref_value_ok(args[0])
    if name == "pref_key_ok":
        return settings.PREF_KEY_RE.match(args[0]) is not None
    return getattr(settings, name)(*args)


def _settings_calls(w, calls):
    return [_caught(lambda c=c: _settings_one(c[0], c[1:])) for c in calls]


# -- captions --------------------------------------------------------------------------

class CaptionError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


@contextlib.contextmanager
def _dvdcc(spec, calls):
    """captions' dvdcc as the case says: what each call is given, and
    CaptionError (or ValueError) from the one named in `fail`."""
    fail = spec.get("fail")

    def step(name, value, *given):
        calls.append([name] + list(given))
        if fail == name:
            if spec.get("plain"):
                raise ValueError(spec.get("message", "bad"))
            raise CaptionError(spec.get("message", "bad"))
        return value

    fake_c = SimpleNamespace(
        load=lambda path, offset, position, standard: step(
            "scc", [[{"scc": path, "offset": offset, "position": position, "standard": standard}], ["n1"]],
            path, offset, position, standard),
        from_cues=lambda cues, position: step("cues", [cues, [position]], cues, position),
        inject_file=lambda path, schedule: step("inject", {"injected": path, "schedule": schedule}, path, schedule))
    fake_s = SimpleNamespace(
        load_subtitles=lambda path, standard: step("subs", [{"cue": path, "standard": standard}], path, standard),
        shifted=lambda cues, offset: step("shift", cues + [{"shift": offset}], cues, offset))
    saved = (captions.captions, captions.subtitles, captions.CaptionError)
    captions.captions, captions.subtitles, captions.CaptionError = fake_c, fake_s, CaptionError
    try:
        yield
    finally:
        captions.captions, captions.subtitles, captions.CaptionError = saved


def _captions_load(path, offset, position, standard, cc):
    calls = []
    with _dvdcc(cc, calls):
        r = _caught(lambda: captions.load(path, offset, position, standard))
    return {"result": r, "calls": calls}


def _captions_inject(path, schedule, cc):
    calls = []
    with _dvdcc(cc, calls):
        r = _caught(lambda: captions.inject_file(path, schedule))
    return {"result": r, "calls": calls}


# -- later -------------------------------------------------------------------------------

def _dt(parts):
    import datetime
    return datetime.datetime(*parts)


def _later_parse(text, now):
    r = _caught(lambda: later.parse_at(text, _dt(now)))
    if "ok" in r and r["ok"] is not None:
        r["ok"] = r["ok"].isoformat()
    return r


def _later_wait(when, start, cancel_after, fn):
    t = [float(start)]
    sleeps, steps = [], []
    tok = tools.CancelToken()

    def clock():
        return t[0]

    def sleep(x):
        sleeps.append(x)
        t[0] += x
        if len(sleeps) == cancel_after:
            tok.cancel()

    class Rep:
        def step(self, name, text, item=None):
            steps.append([name, text, item])
    tz = os.environ.get("TZ")
    os.environ["TZ"] = "UTC"
    time.tzset()
    try:
        with tools.cancellable(tok):
            if fn == "pause":
                r = _caught(lambda: later.pause(when, clock=clock, sleep=sleep))
            else:
                r = _caught(lambda: later.wait_until(None if when is None else _dt(when), Rep(),
                                                     clock=clock, sleep=sleep))
    finally:
        if tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = tz
        time.tzset()
    return {"result": r, "sleeps": sleeps, "steps": steps}


# -- encode --------------------------------------------------------------------------------

def _title(d):
    d = dict(d)
    d.setdefault("id", "t1")
    d.setdefault("name", "Title")
    d.setdefault("source", "/m/a.mp4")
    d.setdefault("chapters", [])
    d["clips"] = [project.Clip(**c) for c in d.get("clips", [])]
    d["audio_tracks"] = [project.AudioTrack(**a) for a in d.get("audio_tracks", [])]
    d["buttons"] = [project.TitleButton(**{"id": "b", "x": 0, "y": 0, "width": 8, "height": 8, "action": "a",
                                           "end": None, **b}) for b in d.get("buttons", [])]
    return project.Title(**d)


def _disc(d):
    return project.Disc(label="L", standard=d.get("standard", "NTSC"), aspect=d.get("aspect", "4:3"),
                        target="DVD5", first_play="m")


def _probe_fn(answers, asked):
    def probe(path):
        asked.append(path)
        a = answers.get(path)
        if a == "error":
            raise errors.ToolFailedError(f"ffprobe cannot read {path}")
        return _fracs(a) if a is not None else {}
    return probe


def _encode_call(name, w, args):
    """encode's function `name`, its arguments made as it takes them."""
    side = {}
    a = list(args)
    T = _title
    D = _disc
    I = _fracs  # noqa: E741
    f = {
        "probe": lambda: encode.probe(*a),
        "hdr": lambda: encode._hdr(a[0], a[1]),
        "stream_length": lambda: encode._stream_length(a[0], a[1]),
        "cut_off": lambda: encode.cut_off(os.path.join(w.root, a[0])),
        "picture_length": lambda: encode.picture_length(a[0]),
        "last_picture": lambda: encode._last_picture(a[0], a[1], a[2]),
        "check_end": lambda: encode.check_end(T(dict(a[0], **{
            k: os.path.join(w.root, a[0][k]) for k in ("source",) if k in a[0]}, clips=[
                dict(c, source=os.path.join(w.root, c["source"])) for c in a[0].get("clips", [])])), I(a[1]), a[2]),
        "rotation": lambda: encode._rotation(a[0]),
        "chapters": lambda: encode._chapters(a[0]),
        "float": lambda: encode._float(a[0]),
        "ratio": lambda: encode._ratio(a[0]),
        "fit_geometry": lambda: encode.fit_geometry(*a),
        "video_mode": lambda: encode.video_mode(T(a[0]), I(a[1]), D(a[2])),
        "is_ivtc": lambda: encode.is_ivtc(T(a[0])),
        "fill_crop": lambda: encode.fill_crop(I(a[0]), a[1]),
        "pad_color": lambda: encode.pad_color(a[0]),
        "title_fit": lambda: encode.title_fit(T(a[0])),
        "tone_map_filter": lambda: encode.tone_map_filter(I(a[0])),
        "fit_filter": lambda: encode.fit_filter(I(a[0]), D(a[1]), **a[2]),
        "plan_bitrate": lambda: encode.plan_bitrate(a[0], a[1], **a[2]),
        "peak_bitrate": lambda: encode.peak_bitrate(a[0]),
        "thread_args": lambda: encode.thread_args(a[0], a[1]),
        "color_args": lambda: encode._color_args(D(a[0])),
        "stream_bits": lambda: encode.stream_bits(a[0]),
        "title_streams": lambda: encode.title_streams(T(a[0]), _probe_fn(a[1], side.setdefault("asked", []))),
        "lpcm_reduces": lambda: encode.lpcm_reduces(T(a[0]), a[1], a[2]),
        "lpcm_plan": lambda: encode.lpcm_plan(T(a[0]), a[1], a[2]),
        "lpcm_dither": lambda: encode.lpcm_dither(T(a[0]), a[1], a[2]),
        "lpcm_filter": lambda: encode.lpcm_filter(T(a[0]), a[1]),
        "copy_args": lambda: encode.copy_args(T(a[0])),
        "audio_args": lambda: encode.audio_args(*a),
        "limiter": lambda: encode.limiter(a[0]),
        "shift_filter": lambda: encode.shift_filter(a[0]),
        "loudnorm": lambda: encode._loudnorm(a[0], a[1]),
        "measure_loudness": lambda: encode.measure_loudness(*a),
        "sound_filters": lambda: encode.sound_filters(T(a[0]), _measure(a[1], side)),
        "limited": lambda: encode.limited(T(a[0])),
        "audio_graph": lambda: encode.audio_graph(T(a[0]), I(a[1]), a[2]),
        "clip_fades": lambda: encode.clip_fades(T(a[0])),
        "clip_graph": lambda: encode.clip_graph(T(a[0]), I(a[1]), D(a[2]), a[3], a[4], a[5], a[6]),
        "measure_clips": lambda: encode._measure_clips(T(a[0]), I(a[1]), D(a[2]), a[3]),
        "sound_only": lambda: encode.sound_only(I(a[0]), T(a[1]), D(a[2])),
        "still_input": lambda: encode.still_input(I(a[0]), tuple(a[1]), a[2], tuple(a[3])),
        "is_film": lambda: encode.is_film(I(a[0]), D(a[1])),
        "key_frame_list": lambda: encode.key_frame_list(a[0]),
        "longest_gop": lambda: encode.longest_gop(a[0], a[1]),
        "audio_rates": lambda: encode.audio_rates(a[0], a[1]),
        "dvd_compliance": lambda: encode.dvd_compliance(I(a[0]), D(a[1]), a[2]),
        "source_video_bps": lambda: encode.source_video_bps(I(a[0]), a[1]),
        "run_ffmpeg": lambda: encode.run_ffmpeg(a[0], a[1], a[2], _progress(a[3], side), a[4], a[5],
                                                _through(a[6])),
        "encode_title": lambda: encode.encode_title(T(a[0]), I(a[1]), D(a[2]), a[3], a[4], a[5], a[6],
                                                    _progress(a[7], side), I(a[8]), a[9]),
        "video_args": lambda: encode._video_args(T(a[0]), D(a[1]), a[2], a[3], a[4]),
        "extract_thumbnail": lambda: encode.extract_thumbnail(a[0], I(a[1]), D(a[2]), a[3], tuple(a[4]), a[5],
                                                              a[6], a[7]),
    }[name]
    calls = []
    with _dvdcc({}, calls):
        r = _caught(f)
    if calls:
        side["captions"] = calls
    return {"result": r, **side}


def _measure(spec, side):
    if spec == "none":
        return None

    def measure():
        side["measured"] = side.get("measured", 0) + 1
        if spec == "fail":
            raise errors.ToolFailedError("loudnorm failed")
        return spec
    return measure


def _progress(on, side):
    if not on:
        return None
    side["progress"] = []
    return side["progress"].append


def _through(kind):
    if kind is None:
        return None

    def through(reader, writer):
        data = reader.read()
        if kind == "fail":
            raise ValueError("through failed")
        writer.write(data.upper() if kind == "upper" else data)
    return through


# -- silencechapters -------------------------------------------------------------------------

# rust_parity_cli's recorded font (fontfaces.Font measuring a case's advances)
RECORDED = []


@contextlib.contextmanager
def _fonts(spec):
    from oncemore import fontfaces, menu as menu_module
    Recorded = RECORDED[0]

    def find_font(explicit, text):
        if spec.get("none"):
            raise errors.OncemoreError("no usable font found")
        if spec.get("missing"):
            raise errors.OncemoreError(f"font file not found: {explicit}")
        bad = [c for c in text if c in spec.get("bad", "")]
        if bad:
            raise errors.OncemoreError(f"no font draws {bad[0]}")
        return "/fonts/menu.ttf"

    def font(path):
        if spec.get("font") is None:
            raise fontfaces.FontError("cannot read the font")
        return Recorded(spec["font"])
    saved = (menu_module.find_font, fontfaces.font)
    menu_module.find_font, fontfaces.font = find_font, font
    try:
        yield
    finally:
        menu_module.find_font, fontfaces.font = saved


def _sc_call(name, w, args, fonts):
    S = silencechapters
    a = list(args)
    side = {}
    font = None
    if name == "menu" and a[6] is not None:
        font = RECORDED[0](a[6])

    def keep(data):
        side["data"] = data
        return data

    f = {
        "silences": lambda: S.silences(*a),
        "check_edge": lambda: S.check_edge(*a),
        "edges": lambda: S.edges(*a),
        "ends_said": lambda: S._ends_said(*a),
        "act_starts": lambda: S.act_starts(*a),
        "envelope": lambda: S.envelope(*a),
        "correlate": lambda: S.correlate(*a),
        "average": lambda: S._average(a[0]),
        "marker_plays": lambda: S.marker_plays(*a),
        "clock": lambda: S._clock(a[0]),
        "cut_marker": lambda: S.cut_marker(*a),
        "clean": lambda: S.clean(a[0]),
        "sound_of": lambda: S.sound_of(a[0]),
        "stream_of": lambda: S.stream_of(a[0]),
        "check_no_attack": lambda: S.check_no_attack(*a),
        "check_sound": lambda: S._check_sound(*a),
        "plan": lambda: S.plan(a[0], a[1], **a[2]),
        "label_font": lambda: (lambda f: None if f is None else "font")(S.label_font(*a)),
        "heading_of": lambda: S.heading_of(a[0]),
        "check_names": lambda: S.check_names(*a),
        "page_ids": lambda: S.page_ids(*a),
        "is_page": lambda: S.is_page(*a),
        "menu_options": lambda: S.menu_options(a[0]),
        "grid": lambda: S.grid(*a),
        "menu": lambda: S.menu(a[0], a[1], a[2], a[3], a[4], a[5], font, a[7], a[8], a[9]),
        "retheme": lambda: (S.retheme(a[0], a[1], a[2], a[3]), keep(a[0]))[0],
        "retheme_all": lambda: (S.retheme_all(a[0], a[1]), keep(a[0]))[0],
        "names_of": lambda: S.names_of(a[0], a[1]),
        "relabel": lambda: (lambda r: (keep(a[0]), r)[1])(S.relabel(a[0], a[1], a[2], a[3], a[4])),
        "added": lambda: (S._added(a[0], a[1]), keep(a[1]))[0],
        "heading_kept": lambda: S._heading_kept(*a),
        "route": lambda: (S._route(*a), keep(a[0]))[0],
        "menu_id_for": lambda: S.menu_id_for(*a),
        "effects": lambda: S.effects(*a),
        "set_chapters": lambda: (S._set_chapters(a[0], a[1]), keep(a[0]))[0],
        "apply": lambda: (lambda r: (keep([a[0], a[2]]), r)[1])(S.apply(*a)),
    }[name]
    with _fonts(fonts or {}):
        r = _caught(f)
    if "data" not in side and name in ("retheme", "retheme_all", "relabel", "added", "route", "set_chapters",
                                       "apply"):
        side["data"] = _plain([a[0], a[2]] if name == "apply" else a[1] if name == "added" else a[0])
    return {"result": r, **_plain(side)}


# -- the table ------------------------------------------------------------------------------

ENCODE = ["probe", "hdr", "stream_length", "cut_off", "picture_length", "last_picture", "check_end", "rotation", "chapters", "float", "ratio", "fit_geometry",
          "video_mode", "is_ivtc", "fill_crop", "pad_color", "title_fit", "tone_map_filter", "fit_filter",
          "plan_bitrate", "peak_bitrate", "thread_args", "color_args", "stream_bits", "title_streams",
          "lpcm_reduces", "lpcm_plan", "lpcm_dither", "lpcm_filter", "copy_args", "audio_args", "limiter",
          "shift_filter", "loudnorm", "measure_loudness", "sound_filters", "limited", "audio_graph",
          "clip_fades", "clip_graph", "measure_clips", "sound_only", "still_input", "is_film", "key_frame_list", "longest_gop",
          "audio_rates", "dvd_compliance", "source_video_bps", "run_ffmpeg", "encode_title", "video_args",
          "extract_thumbnail"]

SILENCE = ["silences", "check_edge", "edges", "ends_said", "act_starts", "envelope", "correlate", "average",
           "marker_plays", "clock", "cut_marker", "clean", "sound_of", "stream_of", "check_no_attack",
           "check_sound", "plan", "label_font", "heading_of", "check_names", "page_ids", "is_page",
           "menu_options", "grid", "menu", "retheme", "retheme_all", "names_of", "relabel", "added",
           "heading_kept", "route", "menu_id_for", "effects", "set_chapters", "apply"]


def _encode_fn(name):
    return _on_world(lambda w, *args: _encode_call(name, w, args))


def _silence_fn(name):
    return _on_world(lambda w, fonts, *args: _sc_call(name, w, args, fonts))


FUNCTIONS7A = {
    "tools.calls": _on_world(_tools_calls),
    "tools.run": _on_world(_tools_run),
    "tools.token": _tools_token,
    "settings.calls": _on_world(_settings_calls),
    "captions.load": _captions_load,
    "captions.inject_file": _captions_inject,
    "later.parse_at": _later_parse,
    "later.wait_until": lambda when, start, cancel_after: _later_wait(when, start, cancel_after, "wait"),
    "later.pause": lambda seconds, start, cancel_after: _later_wait(seconds, start, cancel_after, "pause"),
    "contract.contract": lambda: contract.contract(),
    **{f"encode.{n}": _encode_fn(n) for n in ENCODE},
    **{f"silencechapters.{n}": _silence_fn(n) for n in SILENCE},
}
