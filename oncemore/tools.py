"""External program discovery, `doctor`, and a subprocess runner.

oncemore never links against media libraries; it drives these programs:

  ffmpeg / ffprobe    encoding, menu rendering, probing
  ISO image          hdiutil (macOS built-in) / genisoimage / mkisofs, which write
                     the UDF file system DVD players need; xorriso as a last resort
"""

import contextlib
import contextvars
import io
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

from .errors import Cancelled, MissingToolsError, OncemoreError, ToolFailedError

# Homebrew's plain `ffmpeg` formula is built without libfreetype, so it has no
# `drawtext` filter. `ffmpeg-full` has it but is keg-only (not on PATH), so we
# look inside its keg before falling back to PATH.
_FFMPEG_KEGS = (
    "/opt/homebrew/opt/ffmpeg-full/bin",
    "/usr/local/opt/ffmpeg-full/bin",
)

# Oncemore.app carries its own ffmpeg and ffprobe (macos/build_ffmpeg.sh) in
# Contents/Resources/ffmpeg, next to Contents/Resources/app/oncemore; they come
# before Homebrew's (DECISIONS §130).
_BUNDLED_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "ffmpeg")

_ENV_OVERRIDE = {
    "ffmpeg": "ONCEMORE_FFMPEG",
    "ffprobe": "ONCEMORE_FFPROBE",
    "xorriso": "ONCEMORE_XORRISO",
    "genisoimage": "ONCEMORE_GENISOIMAGE",
    "mkisofs": "ONCEMORE_MKISOFS",
}

_VERSION_ARGS = {
    "ffmpeg": ["-hide_banner", "-version"],
    "ffprobe": ["-hide_banner", "-version"],
    "xorriso": ["-version"],
    "genisoimage": ["-version"],
    "mkisofs": ["-version"],
    "hdiutil": None,
}

REQUIRED = ("ffmpeg", "ffprobe")
# "builtin" is udfkit's UDF + ISO 9660 writer (discimage.py), always
# there; then the external UDF-capable tools; xorriso writes no UDF (iso.py)
ISO_TOOLS = ("builtin", "hdiutil", "genisoimage", "mkisofs", "xorriso")
UDF_TOOLS = ("builtin", "hdiutil", "genisoimage", "mkisofs")
EXTERNAL_ISO_TOOLS = ISO_TOOLS[1:]

_cache = {}


def is_macos():
    return sys.platform == "darwin"


def install_hint(names=None):
    """Return a copy-pasteable install command for the current platform."""
    if is_macos():
        pkgs = {"ffmpeg": "ffmpeg-full", "ffprobe": "ffmpeg-full", "xorriso": "xorriso",
                "drawtext": "ffmpeg-full", "genisoimage": "cdrtools", "mkisofs": "cdrtools", "iso": None}
        cmd = "brew install"
    else:
        pkgs = {"ffmpeg": "ffmpeg", "ffprobe": "ffmpeg", "xorriso": "xorriso", "drawtext": "ffmpeg",
                "genisoimage": "genisoimage", "mkisofs": "genisoimage", "iso": "genisoimage"}
        cmd = "sudo apt-get install -y"
    wanted = names or ["ffmpeg", "iso"]
    out = []
    for n in wanted:
        p = pkgs.get(n, n)
        if p and p not in out:
            out.append(p)
    return f"{cmd} {' '.join(out)}"


def find(name):
    """Absolute path of an external program, or None."""
    if name in _cache:
        return _cache[name]
    path = None
    env = _ENV_OVERRIDE.get(name)
    chosen = bool(env and os.environ.get(env))
    if chosen:
        # (a program named by its variable is that program or none: no other
        # ffmpeg is used in its place; DECISIONS §425)
        cand = os.environ[env]
        path = cand if os.path.isfile(cand) else shutil.which(cand)
    if path is None and not chosen and name in ("ffmpeg", "ffprobe"):
        cand = os.path.join(_BUNDLED_DIR, name)
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            path = cand
    if path is None and not chosen and name in ("ffmpeg", "ffprobe") and is_macos():
        for keg in _FFMPEG_KEGS:
            cand = os.path.join(keg, name)
            if os.access(cand, os.X_OK):
                path = cand
                break
    if path is None and not chosen:
        path = shutil.which(name)
    _cache[name] = path
    return path


def reset_cache():
    _cache.clear()


def drawtext_option(name, ffmpeg=None):
    """Whether this ffmpeg's drawtext has an option (text_align: 6.1 on)."""
    key = ("drawtext_option", name, ffmpeg)
    if key not in _cache:
        ffmpeg = ffmpeg or find("ffmpeg")
        ok = False
        if ffmpeg:
            try:
                out = subprocess.run([ffmpeg, "-hide_banner", "-h", "filter=drawtext"],
                                     capture_output=True, text=True, timeout=30).stdout
                ok = re.search(rf"^\s*{re.escape(name)}\s", out, re.M) is not None
            except (OSError, subprocess.SubprocessError):
                ok = False
        _cache[key] = ok
    return _cache[key]


def has_filter(name, ffmpeg=None):
    """Whether this ffmpeg has the filter `name` (zscale: built with zimg)."""
    key = ("filter", name, ffmpeg)
    if key not in _cache:
        ffmpeg = ffmpeg or find("ffmpeg")
        ok = False
        if ffmpeg:
            try:
                out = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True,
                                     text=True, timeout=30).stdout
                ok = re.search(rf"^\s*\S+\s+{re.escape(name)}\s", out, re.M) is not None
            except (OSError, subprocess.SubprocessError):
                ok = False
        _cache[key] = ok
    return _cache[key]


def has_encoder(name, ffmpeg=None):
    """Whether this ffmpeg has the encoder `name` (`ffmpeg -encoders`;
    h264_videotoolbox: a Mac's ffmpeg)."""
    key = ("encoder", name, ffmpeg)
    if key not in _cache:
        ffmpeg = ffmpeg or find("ffmpeg")
        ok = False
        if ffmpeg:
            try:
                out = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True,
                                     text=True, timeout=30).stdout
                ok = re.search(rf"^\s*\S{{6}}\s+{re.escape(name)}\s", out, re.M) is not None
            except (OSError, subprocess.SubprocessError):
                ok = False
        _cache[key] = ok
    return _cache[key]


def has_drawtext(ffmpeg=None):
    key = ("drawtext", ffmpeg)
    if key in _cache:
        return _cache[key]
    ffmpeg = ffmpeg or find("ffmpeg")
    ok = False
    if ffmpeg:
        try:
            out = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True,
                                 text=True, timeout=30).stdout
            ok = re.search(r"^\s*\S+\s+drawtext\s", out, re.M) is not None
        except (OSError, subprocess.SubprocessError):
            ok = False
    _cache[key] = ok
    return ok


def version(name):
    path = find(name)
    if not path:
        return None
    args = _VERSION_ARGS.get(name, ["--version"])
    if args is None:
        return "present"
    try:
        p = subprocess.run([path] + args, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    text = (p.stdout or "") + (p.stderr or "")
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.search(r"version\s+([0-9][\w.\-~+]*)", line, re.I) or \
            re.search(r"xorriso\s+([0-9][\w.]*)", line)
        if m:
            return m.group(1).rstrip(".,")
    return "unknown"


def iso_tool(preferred="auto"):
    """Pick the ISO backend: (name, path)."""
    order = ISO_TOOLS if preferred == "auto" else (preferred,)
    for n in order:
        if n == "builtin":
            return n, None
        if n == "hdiutil" and not is_macos():
            continue
        p = find(n)
        if p:
            return n, p
    return None, None


def require(names, need_drawtext=False, need_iso=False, iso_preference="auto"):
    """Raise MissingToolsError listing everything that is missing."""
    missing = [n for n in names if not find(n)]
    problems = [f"{n} not found" for n in missing]
    if need_drawtext and "ffmpeg" not in missing and not has_drawtext():
        missing.append("drawtext")
        problems.append(f"ffmpeg at {find('ffmpeg')} has no 'drawtext' filter (built without libfreetype)")
    if need_iso and iso_tool(iso_preference)[0] is None:
        if iso_preference == "auto":
            missing.append("iso")
            problems.append("no ISO tool found (hdiutil, genisoimage, mkisofs or xorriso)")
        else:
            missing.append(iso_preference)
            problems.append(f"{iso_preference} not found")
    if missing:
        hint = f"Install with:  {install_hint(missing)}"
        if is_macos() and ("drawtext" in missing or "ffmpeg" in missing):
            hint += ("\n(Homebrew's plain 'ffmpeg' lacks drawtext; oncemore finds the keg-only "
                     "'ffmpeg-full' automatically, or set ONCEMORE_FFMPEG / ONCEMORE_FFPROBE.)")
        raise MissingToolsError("Missing external tools: " + "; ".join(problems), hint=hint,
                                details={"missing": missing}, code="tools_missing",
                                params={"tools": ", ".join(missing),
                                        "install": install_hint(missing)})


def doctor():
    """Collect tool status as a list of dicts (used by `oncemore doctor`)."""
    rows = []
    for n in REQUIRED + EXTERNAL_ISO_TOOLS:
        if n == "hdiutil" and not is_macos():
            continue
        p = find(n)
        row = {"name": n, "path": p, "version": version(n) if p else None,
               "required": n in REQUIRED}
        if n == "ffmpeg" and p:
            row["drawtext"] = has_drawtext()
        rows.append(row)
    return {
        "platform": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": platform.python_version(),
        "tools": rows,
        "iso_tool": iso_tool()[0],
        "iso_udf": iso_tool()[0] in UDF_TOOLS,
    }


def still_input(path):
    """ffmpeg options before `-i` for a still picture. A GIF goes through the
    image2 demuxer (the gif demuxer takes no -loop), which reads its first
    picture only."""
    if os.path.splitext(path)[1].lower() == ".gif":
        return ["-f", "image2", "-c:v", "gif"]
    return []


def tail(text, lines=25):
    parts = (text or "").strip().splitlines()
    return "\n".join(parts[-lines:])


# -- why a program failed, when its output says (DECISIONS §198) -------------------
# A program stops on a full disk or a file that is not there as it does on
# anything else; the error then names that cause (with its own code), not
# the program: "ffmpeg failed" sent people to ffmpeg for a full disk.
_DISK_FULL = re.compile(r"no space left on device|disk quota exceeded|"
                        r"not enough (?:free )?space on the disk", re.I)
_OPENING = re.compile(r"^Error opening (?:input|output) file (.+?)\.?$", re.M)
_NO_FILE = re.compile(r"^([^\[\n][^\n]*?): No such file or directory$", re.M | re.I)
_DENIED = re.compile(r"^([^\[\n][^\n]*?): Permission denied$", re.M | re.I)


def os_failure(e):
    """The OncemoreError for an OSError oncemore met itself (writing a file,
    reading one), named after its cause; None for another."""
    import errno
    path = e.filename or ""
    if e.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
        return ToolFailedError(f"the disk is full: {path or 'a file'} could not be written",
                               hint="Make room on the disk (the output folder, the media cache "
                                    "and the temporary folder are on it), then try again.",
                               code="disk_full", params={"tool": "oncemore"})
    where = os.path.dirname(path)
    if e.errno == errno.ENOENT and where and not os.path.lexists(where):
        return OncemoreError(f"the folder {where} does not exist", hint="Make the folder, or choose another one, "
                             "then try again.", code="folder_missing", params={"path": where})
    if e.errno == errno.ENOENT:
        return ToolFailedError(f"a file is not there{': ' + path if path else ''}",
                               hint="Put the file back, or choose it again, then try again.",
                               code="file_missing", params={"tool": "oncemore", "path": path})
    if path and (e.errno == errno.ENOTDIR or e.errno == errno.EEXIST and os.path.isfile(path)):
        # (an image's own path typed as the output folder: the first part of it that is there; §514)
        where = path
        while not os.path.lexists(where) and os.path.dirname(where) != where:
            where = os.path.dirname(where)
        return OncemoreError(f"{where} is a file, not a folder", hint="Choose a folder, then try again.",
                             code="not_a_folder", params={"path": where})
    if path and e.errno == errno.EISDIR:
        return OncemoreError(f"{path} is a folder, not a file", hint="Choose a file, then try again.",
                             code="not_a_file", params={"path": path})
    if path and e.errno == errno.ENAMETOOLONG:
        name = os.path.basename(path)
        return OncemoreError(f"the name is too long: {name[:40]}...", hint="Choose a shorter name, then try again.",
                             code="name_too_long", params={"name": name[:40] + "..."})
    if path and e.errno == errno.ELOOP:
        return OncemoreError(f"{path} is a link that leads back to itself", hint="Choose the file or folder itself, "
                             "then try again.", code="link_loop", params={"path": path})
    # (a disk that only reads, a DVD or a shared one, as a folder that may not be written: §514)
    if e.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
        # (oncemore's own write, not a program's: exit 1, not 4. A file or a
        # work folder made in a folder that may not be written: that folder,
        # the one chosen, not the hidden name oncemore gave its work; §362)
        where = path
        while where and not os.path.lexists(where) and os.path.dirname(where) != where:
            where = os.path.dirname(where)
        if where and where != path and os.path.isdir(where) and not os.access(where, os.W_OK):
            return OncemoreError(f"cannot write in {where}: the folder is read-only",
                                 hint="Choose an output folder you may write in (or change "
                                      "this folder's permissions), then try again.",
                                 code="folder_read_only", params={"path": where})
        return OncemoreError(f"no permission to read or write {path}", code="file_denied",
                             params={"tool": "oncemore", "path": path})
    if path and e.errno == errno.EIO:
        return OncemoreError(f"{path} could not be read or written: the disk it is on gives an error",
                             hint="Check that disk and its cable (a scratched disc: clean it), then try again.",
                             code="disk_error", params={"path": path})
    return None


def failed(label, why, output, details=None):
    """The ToolFailedError for program `label` that `why` ("failed (exit 1)"),
    named after the cause its `output` gives when it gives one: a full disk
    (disk_full), a file that is not there (file_missing) or may not be read
    or written (file_denied); else tool_failed."""
    details = dict(details or {}, output=tail(output))
    text = output or ""
    if _DISK_FULL.search(text):
        return ToolFailedError(f"the disk is full: {label} could not write its output",
                               hint="Make room on the disk (the output folder, the media cache "
                                    "and the temporary folder are on it), then try again.",
                               details=details, code="disk_full", params={"tool": label})
    if re.search(r"no such file or directory", text, re.I):
        m = _OPENING.search(text) or _NO_FILE.search(text)
        path = m.group(1).strip() if m and not m.group(1).startswith("Error ") else ""
        return ToolFailedError(f"a file is not there{': ' + path if path else ''} ({label} "
                               "could not open it)",
                               hint="Put the file back, or choose it again, then try again.",
                               details=details, code="file_missing",
                               params={"tool": label, "path": path})
    m = _DENIED.search(text)
    if m and not m.group(1).startswith("Error "):
        return ToolFailedError(f"no permission to read or write {m.group(1).strip()} ({label})",
                               details=details, code="file_denied",
                               params={"tool": label, "path": m.group(1).strip()})
    return ToolFailedError(f"{label} {why}", details=details, code="tool_failed",
                           params={"tool": label})


# -- stopping a job (DECISIONS §188) ---------------------------------------------
# A job (a build, a transcode, a burn) runs with a CancelToken as the current
# one (`cancellable`). Every program started through `popen` (tools.run and
# encode.run_ffmpeg) is registered with it; `cancel()` stops them all at once
# and the job's next check (`check_cancelled`, called on each step and
# progress report) raises Cancelled, so the job ends within a second or two.

class CancelToken:
    """A job's controls: Cancel (DECISIONS §188), and Pause / Resume and a
    lower priority for its programs (§236). Paused, its programs are stopped
    (SIGSTOP) and continued (SIGCONT) on Resume, a program started meanwhile
    waits, and the job's own steps wait at their next check. A burn cannot
    be paused (`unpausable`): a writer stopped half way spoils the disc."""
    # (a program asked to stop that is still running after this long is killed)
    TERM_GRACE = 2.0
    LOW_NICE = 10                  # (Lower priority: the programs' niceness)

    def __init__(self, low=False):
        self.cancelled = False
        self.low = bool(low)
        self._procs = set()
        self._lock = threading.Lock()
        self._running = threading.Event()      # (set while not paused)
        self._running.set()
        self._paused_at = None
        self._paused_total = 0.0
        self._unpausable = 0

    @property
    def paused(self):
        return self._paused_at is not None

    @property
    def pausable(self):
        return self._unpausable == 0

    def clock(self, now=None):
        """Seconds of the monotonic clock without the time spent paused: a
        job's elapsed time, its estimate of the time left and its programs'
        time limits count in it."""
        now = time.monotonic() if now is None else now
        with self._lock:
            held = (now - self._paused_at) if self._paused_at is not None else 0.0
            return now - self._paused_total - held

    def cancel(self):
        with self._lock:
            self.cancelled = True
            procs = list(self._procs)
        self.resume()                          # (a stopped program cannot end itself)
        for p in procs:
            stop(p, self.TERM_GRACE)

    def pause(self):
        """Stop the job's programs; False when it cannot be paused now (a
        burn) or was stopped."""
        with self._lock:
            if self.cancelled or self._unpausable:
                return False
            if self._paused_at is None:
                self._paused_at = time.monotonic()
                self._running.clear()
            procs = list(self._procs)
        for p in procs:
            _signal(p, "SIGSTOP")
        return True

    def resume(self):
        with self._lock:
            if self._paused_at is None:
                return
            self._paused_total += time.monotonic() - self._paused_at
            self._paused_at = None
            procs = list(self._procs)
        for p in procs:
            _signal(p, "SIGCONT")
        self._running.set()

    def set_low(self, low):
        """Lower priority on or off. On: the programs running now and those
        started later run at niceness LOW_NICE. Off: those started later run
        as usual (a program's niceness cannot be lowered again without
        privileges)."""
        with self._lock:
            self.low = bool(low)
            procs = list(self._procs) if low else []
        for p in procs:
            _lower(p, self.LOW_NICE)

    def wait_running(self):
        """Wait while the job is paused (not when it was stopped)."""
        while not self._running.wait(0.5):
            if self.cancelled:
                return

    @contextlib.contextmanager
    def unpausable(self):
        """A block that is never paused (a burn): it waits for a pause to
        end before it starts."""
        while True:
            self.wait_running()
            self.check()
            with self._lock:
                if self._paused_at is None:
                    self._unpausable += 1
                    break
        try:
            yield self
        finally:
            with self._lock:
                self._unpausable -= 1

    def register(self, proc):
        with self._lock:
            self._procs.add(proc)
            late = self.cancelled
            paused = self._paused_at is not None
            low = self.low and not self._unpausable     # (a burn keeps its priority)
        if low:
            _lower(proc, self.LOW_NICE)
        if late:
            stop(proc, self.TERM_GRACE)
        elif paused:
            _signal(proc, "SIGSTOP")

    def unregister(self, proc):
        with self._lock:
            self._procs.discard(proc)

    def check(self):
        self.wait_running()
        if self.cancelled:
            raise Cancelled("stopped")


def _signal(proc, name):
    sig = getattr(signal, name, None)
    if sig is None or proc.poll() is not None:
        return
    try:
        os.kill(proc.pid, sig)
    except OSError:
        pass


def _lower(proc, nice):
    """Run a program at niceness `nice` (or nicer than it is)."""
    if not hasattr(os, "setpriority"):
        return
    try:
        if os.getpriority(os.PRIO_PROCESS, proc.pid) < nice:
            os.setpriority(os.PRIO_PROCESS, proc.pid, nice)
    except OSError:
        pass


_token = contextvars.ContextVar("oncemore_cancel_token", default=None)


def current_token():
    return _token.get()


@contextlib.contextmanager
def cancellable(token):
    """Run the block with `token` as the current CancelToken."""
    reset = _token.set(token)
    try:
        yield token
    finally:
        _token.reset(reset)


def check_cancelled():
    """Raise Cancelled when the current job was stopped."""
    tok = _token.get()
    if tok is not None:
        tok.check()


def carry(fn):
    """`fn` for a worker thread (a ThreadPoolExecutor's), run with the
    caller's CancelToken (threads do not take the caller's context)."""
    ctx = contextvars.copy_context()
    return lambda *a, **k: ctx.copy().run(fn, *a, **k)


def stop(proc, grace=2.0):
    """Ask a program to stop (SIGTERM), then kill it after `grace` seconds."""
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
    except OSError:
        return

    def later():
        try:
            proc.wait(grace)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
            except OSError:
                pass
    threading.Thread(target=later, daemon=True).start()


def popen(cmd, **kw):
    """subprocess.Popen, registered with the current CancelToken (refused
    when the job was already stopped)."""
    tok = _token.get()
    if tok is not None:
        tok.check()
    proc = subprocess.Popen(cmd, **kw)
    if tok is not None:
        tok.register(proc)
    return proc


def finished(proc):
    """A program started with `popen` is over: forget it, and raise
    Cancelled when it ended because the job was stopped."""
    tok = _token.get()
    if tok is not None:
        tok.unregister(proc)
        tok.check()


def _wait(proc, timeout):
    """proc.wait; the program is killed when the wait is left by an
    exception (Ctrl-C on the command line, a timeout). The time limit does
    not count the time the job was paused (§236)."""
    try:
        clock = _clock()
        if timeout is None or clock is time.monotonic:
            return proc.wait(timeout)
        end = clock() + timeout
        while True:
            left = end - clock()
            if left <= 0:
                raise subprocess.TimeoutExpired(proc.args, timeout)
            try:
                return proc.wait(min(left, 1.0))
            except subprocess.TimeoutExpired:
                continue
    except BaseException:
        _kill(proc)
        raise


def _clock():
    """The current job's clock without its pauses (CancelToken.clock), or
    the monotonic clock outside a job."""
    tok = _token.get()
    return tok.clock if tok is not None else time.monotonic


def _communicate(p, timeout):
    """p.communicate with a time limit that does not count pauses."""
    clock = _clock()
    if timeout is None or clock is time.monotonic:
        return p.communicate(timeout=timeout)
    end = clock() + timeout
    while True:
        left = end - clock()
        if left <= 0:
            raise subprocess.TimeoutExpired(p.args, timeout)
        try:
            return p.communicate(timeout=min(left, 1.0))
        except subprocess.TimeoutExpired:
            continue


def _kill(proc):
    try:
        proc.kill()
    except OSError:
        pass
    try:
        proc.wait(5)
    except (subprocess.TimeoutExpired, OSError):
        pass


def _pieces(stream):
    """The output of a program as it comes, in lines ended by a newline or
    a carriage return (progress lines often rewrite themselves with one)."""
    buf = b""
    while True:
        chunk = stream.read1(4096) if hasattr(stream, "read1") else stream.read(4096)
        if not chunk:
            break
        buf += chunk
        while True:
            cut = min([i for i in (buf.find(b"\n"), buf.find(b"\r")) if i >= 0], default=-1)
            if cut < 0:
                break
            yield buf[:cut + 1].decode("utf-8", "replace")
            buf = buf[cut + 1:]
    if buf:
        yield buf.decode("utf-8", "replace")


def run(cmd, *, cwd=None, env=None, stdin=None, stdout=None, log=None, what=None,
        timeout=None, on_output=None):
    """Run a command; raise ToolFailedError with the tail of its output on failure
    (or when it runs longer than `timeout` seconds), Cancelled when the job
    was stopped meanwhile (the program is then stopped too).

    `log` is a file path that receives stderr (and stdout unless redirected).
    `on_output(text)` is given the program's output, stdout and
    stderr together, a line at a time as it comes; the log still gets all of it.
    """
    full_env = None
    if env:
        full_env = dict(os.environ)
        full_env.update(env)
    label = what or os.path.basename(cmd[0])
    try:
        if on_output is not None and not log:
            # (no log file: the output is kept in memory for the error's tail)
            buf = io.StringIO()
            p = popen(cmd, cwd=cwd, env=full_env, stdin=stdin,
                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            rc = _stream(p, buf, on_output, timeout)
            finished(p)
            if rc is None:
                raise ToolFailedError(f"{label} did not finish within {timeout} s",
                                      details={"output": tail(buf.getvalue())})
            if rc != 0:
                raise failed(label, f"failed (exit {rc})", buf.getvalue())
            return p
        if log:
            os.makedirs(os.path.dirname(log), exist_ok=True)
            with open(log, "w", encoding="utf-8", errors="replace") as lf:
                lf.write("$ " + " ".join(_q(c) for c in cmd) + "\n")
                lf.flush()
                if on_output is not None:
                    p = popen(cmd, cwd=cwd, env=full_env, stdin=stdin,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    rc = _stream(p, lf, on_output, timeout)
                else:
                    p = popen(cmd, cwd=cwd, env=full_env, stdin=stdin,
                              stdout=stdout if stdout is not None else lf, stderr=lf)
                    try:
                        rc = _wait(p, timeout)
                    except subprocess.TimeoutExpired:
                        rc = None
                finished(p)
                if rc is None:
                    lf.flush()
                    with open(log, encoding="utf-8", errors="replace") as rf:
                        out = rf.read()
                    raise ToolFailedError(f"{label} did not finish within {timeout} s",
                                          details={"log": log, "output": tail(out)})
            if p.returncode != 0:
                with open(log, encoding="utf-8", errors="replace") as lf:
                    out = lf.read()
                raise failed(label, f"failed (exit {p.returncode})", out, {"log": log})
            return p
        p = popen(cmd, cwd=cwd, env=full_env, stdin=stdin,
                  stdout=stdout if stdout is not None else subprocess.PIPE,
                  stderr=subprocess.PIPE)
        try:
            out, err = _communicate(p, timeout)
        except subprocess.TimeoutExpired:
            _kill(p)
            finished(p)
            raise ToolFailedError(f"{label} did not finish within {timeout} s")
        except BaseException:
            _kill(p)
            raise
        finished(p)
        p = subprocess.CompletedProcess(cmd, p.returncode, out, err)
    except FileNotFoundError as e:
        raise MissingToolsError(f"Cannot execute {cmd[0]}: {e}", hint=install_hint(),
                                code="tool_cannot_run", params={"tool": os.path.basename(cmd[0])})
    if p.returncode != 0:
        err = p.stderr.decode("utf-8", "replace") if isinstance(p.stderr, bytes) else p.stderr
        raise failed(label, f"failed (exit {p.returncode})", err)
    return p


def _stream(p, lf, on_output, timeout):
    """Copy a program's output to the log and to on_output as it comes;
    its exit code, or None when it ran longer than `timeout` (then killed)."""
    timer = None
    late = threading.Event()
    if timeout:
        # (the time limit does not count the job's pauses: §236)
        clock = _clock()
        end = clock() + timeout
        timer = threading.Event()

        def watch():
            while not timer.wait(0.5):
                if clock() >= end:
                    late.set()
                    _kill(p)
                    return
        threading.Thread(target=watch, daemon=True).start()
    try:
        for piece in _pieces(p.stdout):
            lf.write(piece)
            lf.flush()
            on_output(piece)
        p.stdout.close()
        rc = _wait(p, None)
    except BaseException:
        _kill(p)
        raise
    finally:
        if timer:
            timer.set()
    return None if late.is_set() else rc


def _q(s):
    s = str(s)
    return s if re.fullmatch(r"[\w@%+=:,./-]+", s) else "'" + s.replace("'", "'\\''") + "'"
