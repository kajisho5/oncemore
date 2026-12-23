"""How loud a file's sound is: its loudness (LUFS), its range (LU) and its
highest true peak (dBTP), measured by ffmpeg's ebur128 (EBU R128), which the
build's own loudness follows (DECISIONS §480). Nothing is written.
"""

import re
import subprocess

from . import tools
from .errors import OncemoreError

_VALUE = {"loudness": re.compile(r"^\s+I:\s+(\S+) LUFS\s*$"),
          "range": re.compile(r"^\s+LRA:\s+(\S+) LU\s*$"),
          "peak": re.compile(r"^\s+Peak:\s+(\S+) dBFS\s*$")}
SILENCE = -70.0          # (R128's absolute gate: nothing at all was louder)


def command(path, stream=0):
    """ffmpeg's arguments."""
    # (framelog=verbose: not a line for each tenth of a second)
    return ["-hide_banner", "-nostdin", "-i", path, "-map", f"0:a:{stream}",
            "-vn", "-sn", "-dn", "-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-"]


def read(text):
    """The three values of ebur128's summary (the last one in ffmpeg's
    output); None for what is not there, and all None for silence."""
    at = text.rfind("Summary:")
    out = dict.fromkeys(_VALUE)
    if at < 0:
        return out
    for line in text[at:].splitlines():
        for key, rx in _VALUE.items():
            m = rx.match(line)
            if m:
                try:
                    v = float(m.group(1))
                except ValueError:
                    continue
                out[key] = v if abs(v) < 1e6 else None
    if out["loudness"] is None or out["loudness"] <= SILENCE:
        return dict.fromkeys(_VALUE)
    return out


def measure(path, stream=0):
    """{"loudness", "range", "peak"} of a file's sound stream."""
    tools.require(["ffmpeg"])
    cmd = [tools.find("ffmpeg")] + command(path, stream)
    # (started through tools.popen: Cancel stops it, as a scene detection)
    proc = tools.popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.PIPE, text=True, errors="replace")
    try:
        _, err = proc.communicate(timeout=7200)
    except BaseException:
        tools.stop(proc, 0)
        tools.finished(proc)
        raise
    tools.finished(proc)
    if proc.returncode != 0:
        raise OncemoreError("no sound to measure", details={"output": tools.tail(err)}, code="no_sound")
    return read(err)
