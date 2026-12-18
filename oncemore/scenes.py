"""Scene changes in a video, as chapter suggestions.

ffmpeg's scene score (how much a picture differs from the one before, 0 to
1) is computed on a small copy of the picture; the pictures scoring over
the threshold are cuts. Cuts closer together than `min_gap` seconds (to
the start or to the cut kept before them) are dropped, so a flash or a
quick montage does not become a run of chapters.
"""

import re
import subprocess

from . import tools
from .errors import OncemoreError

SENSITIVITY = {"low": 0.5, "medium": 0.35, "high": 0.2}
THRESHOLD = (0.05, 0.95)     # a threshold given as a number (DECISIONS §161)
MIN_GAP = 1.0                # seconds, the least (no longest: §316)


def settings(sensitivity="medium", threshold=None, min_gap=10.0):
    """(threshold, min_gap) from a sensitivity name or a threshold of its
    own (it wins), checked: OncemoreError says what is out of range."""
    if threshold is None:
        # (a list or a dict is not a name: said, not TypeError; §411)
        if not isinstance(sensitivity, str) or sensitivity not in SENSITIVITY:
            raise OncemoreError(f"sensitivity {sensitivity!r} is not low, medium or high")
        threshold = SENSITIVITY[sensitivity]
    try:
        threshold, min_gap = float(threshold), float(min_gap)
    except (TypeError, ValueError, OverflowError):
        # (OverflowError: an int too large for a float, such as 10**400; §411)
        raise OncemoreError("the threshold and the gap are numbers") from None
    if not THRESHOLD[0] <= threshold <= THRESHOLD[1]:
        raise OncemoreError(f"threshold {threshold:g} is not from {THRESHOLD[0]} to "
                            f"{THRESHOLD[1]}", hint="Lower finds smaller changes "
                                                    "(high is 0.2, low 0.5).")
    if not MIN_GAP <= min_gap < float("inf"):
        raise OncemoreError(f"the least gap {min_gap:g} s is not a number of seconds from "
                            f"{MIN_GAP:g}")
    return threshold, min_gap
_TIME = re.compile(r"pts_time:\s*([0-9]+(?:\.[0-9]+)?)")


def detect(path, threshold=SENSITIVITY["medium"], min_gap=10.0, start=0.0, end=None):
    """Times (seconds from the file's start) of the cuts in `path` between
    `start` and `end`, at least `min_gap` apart and from `start`."""
    if not 0 < threshold < 1:
        raise ValueError("the scene threshold is between 0 and 1")
    tools.require(["ffmpeg"])
    cmd = [tools.find("ffmpeg"), "-hide_banner", "-nostdin"]
    # (reading only that part of the file: both as input options)
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    if end is not None:
        cmd += ["-t", f"{max(0.0, end - start):.3f}"]
    cmd += ["-i", path]
    cmd += ["-an", "-sn", "-dn", "-vf",
            f"scale=320:-2,select='gt(scene\\,{threshold:.3f})',showinfo", "-f", "null", "-"]
    # (started through tools.popen: the app's dialog stops it with the
    # current CancelToken; with none, as subprocess.run; DECISIONS §289)
    proc = tools.popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True, errors="replace")
    try:
        so, se = proc.communicate(timeout=3600)
    except BaseException:
        tools.stop(proc, 0)
        tools.finished(proc)
        raise
    tools.finished(proc)
    p = subprocess.CompletedProcess(cmd, proc.returncode, so, se)
    if p.returncode != 0:
        raise OncemoreError(f"cannot read {path} for scene changes",
                            details={"output": tools.tail(p.stderr)})
    out, last = [], start or 0.0
    for line in p.stderr.splitlines():
        if "Parsed_showinfo" not in line:
            continue
        m = _TIME.search(line)
        if not m:
            continue
        # (with -ss before -i the times start at 0 again)
        t = float(m.group(1)) + (start or 0.0)
        if t - last >= min_gap:
            out.append(round(t, 3))
            last = t
    return out
