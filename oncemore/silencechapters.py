"""Chapters where a recording falls silent, named from a list, with a menu
of the names: a stage show filmed in one take, where each act starts after
a pause (DECISIONS §144).

ffmpeg's silencedetect filter gives each stretch quieter than `noise` dB
for at least `seconds`. The first act starts at the recording's start (a
chapter is always there), and each next act where a silence ends, a little
before it (`preroll`); a silence at either end of the recording starts no
act.

Or each act starts where a recurring piece of sound plays: the music of
the "attack" video shown before every team (`marker`, a sound file of it).
The recording and the marker become envelopes: the loudness, ten times a
second, of six octave bands (ffmpeg band-passes, squares, smooths and
resamples them), in dB. Sliding the marker's envelope along the
recording's, the normalised cross-correlation (the mean taken out, so a
louder or quieter playback matches the same) peaks where it plays; peaks
over `match` (0 to 1), a marker's length apart, are its plays.

The number of acts found must equal the number of names: when it does
not, nothing is guessed; the error lists what was found, so the threshold
or the list can be put right.
"""

import array
import math
import operator
import os
import re
import shutil
import subprocess
import tempfile

from . import tools
from .errors import OncemoreError

_START = re.compile(r"silence_start:\s*(-?[0-9.]+)")
_END = re.compile(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)")
_DURATION = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")

PER_PAGE = 12          # two columns of six
BANDS = (125, 250, 500, 1000, 2000, 4000)    # octave bands (Hz) of the envelopes
RATE = 10              # envelope values a second
COARSE = 3             # frames between the first look at the correlation
EDGE = 1.0             # seconds: a silence this close to either end bounds no act


def silences(path, seconds=5.0, noise=-40.0):
    """[(start, end)] of the stretches of `path` quieter than `noise` dB for
    at least `seconds`, and the file's duration."""
    if seconds <= 0:
        raise ValueError("the silence lasts more than 0 seconds")
    tools.require(["ffmpeg"])
    cmd = [tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-i", path, "-vn", "-sn", "-dn",
           "-af", f"silencedetect=noise={noise:g}dB:d={seconds:g}", "-f", "null", "-"]
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=7200)
    if p.returncode != 0:
        raise OncemoreError(f"cannot read the sound of {path}",
                            details={"output": tools.tail(p.stderr)})
    m = _DURATION.search(p.stderr)
    duration = (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) if m else None
    out, start = [], None
    for line in p.stderr.splitlines():
        s = _START.search(line)
        if s:
            start = max(0.0, float(s.group(1)))
        e = _END.search(line)
        if e and start is not None:
            out.append((round(start, 3), round(float(e.group(1)), 3)))
            start = None
    if start is not None and duration:          # (silent to the end)
        out.append((round(start, 3), round(duration, 3)))
    return out, duration


def act_starts(found, duration, preroll=1.0):
    """The start of each act: 0, then the end of each silence (less
    `preroll`, at most half the silence), leaving out a silence that begins
    at the start or runs to the end."""
    starts = [0.0]
    for s, e in found:
        if s <= EDGE or (duration is not None and e >= duration - EDGE):
            continue
        starts.append(round(max(s + (e - s) / 2, e - preroll), 3))
    return starts


def envelope(path):
    """[(dB of each band)] of `path`, RATE a second."""
    tools.require(["ffmpeg"])
    n = len(BANDS)
    graph = [f"[0:a]aformat=channel_layouts=mono,aresample=16000,asplit={n}"
             + "".join(f"[s{i}]" for i in range(n))]
    for i, f in enumerate(BANDS):
        graph.append(f"[s{i}]bandpass=f={f}:width_type=o:w=1,aeval=val(0)*val(0),"
                     f"lowpass=f={RATE / 2:g},aresample={RATE},"
                     f"aformat=sample_fmts=flt:sample_rates={RATE}:channel_layouts=mono[e{i}]")
    graph.append("".join(f"[e{i}]" for i in range(n)) + f"amerge=inputs={n}[out]")
    p = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-nostdin", "-i", path, "-vn",
                        "-filter_complex", ";".join(graph), "-map", "[out]", "-f", "f32le", "-"],
                       capture_output=True, timeout=7200)
    if p.returncode != 0:
        raise OncemoreError(f"cannot read the sound of {path}",
                            details={"output": tools.tail(p.stderr.decode(errors="replace"))})
    a = array.array("f")
    a.frombytes(p.stdout[:len(p.stdout) // 4 * 4])
    if array.array("f", b"\0\0\x80\x3f")[0] != 1.0:     # (f32le on a big-endian host)
        a.byteswap()
    return [[10 * math.log10(max(x, 0.0) + 1e-10) for x in a[i:i + n]]
            for i in range(0, len(a) - n + 1, n)]


class _Correlator:
    """The normalised cross-correlation of a marker's envelope with a
    recording's, at any frame: the window's sum and sum of squares from
    running totals, the product with the marker (its mean taken out)
    summed in C (map, operator.mul)."""

    def __init__(self, recording, marker):
        n = len(BANDS)
        self.flat = [v for frame in recording for v in frame]
        tpl = [v for frame in marker for v in frame]
        self.size, self.n = len(tpl), n
        mean = sum(tpl) / self.size
        self.tpl = [v - mean for v in tpl]
        self.norm = math.sqrt(sum(v * v for v in self.tpl))
        # running sums at each frame boundary
        self.s1, self.s2 = [0.0], [0.0]
        for k in range(0, len(self.flat), n):
            frame = self.flat[k:k + n]
            self.s1.append(self.s1[-1] + sum(frame))
            self.s2.append(self.s2[-1] + sum(v * v for v in frame))
        self.frames = len(self.flat) // n - self.size // n + 1

    def at(self, k):
        m = self.size // self.n
        s1 = self.s1[k + m] - self.s1[k]
        var = self.s2[k + m] - self.s2[k] - s1 * s1 / self.size
        if var <= 1e-12 or not self.norm:
            return 0.0
        w = self.flat[k * self.n:k * self.n + self.size]
        return sum(map(operator.mul, w, self.tpl)) / (math.sqrt(var) * self.norm)


def _average(env):
    """`env` with each COARSE frames averaged into one."""
    n = len(BANDS)
    return [[sum(f[b] for f in env[i:i + COARSE]) / COARSE for b in range(n)]
            for i in range(0, len(env) - COARSE + 1, COARSE)]


def correlate(recording, marker, step=1):
    """The normalised cross-correlation of `marker`'s envelope at every
    `step`-th frame of `recording`'s (-1 to 1)."""
    c = _Correlator(recording, marker)
    return [c.at(k) for k in range(0, max(c.frames, 0), step)]


def marker_plays(path, marker, match=0.6):
    """[(start, score)] of each play of `marker` in `path`, and the length of
    the marker and the duration of the recording (seconds)."""
    rec, tpl = envelope(path), envelope(marker)
    if len(tpl) < RATE:
        raise OncemoreError(f"{marker}: the marker is shorter than a second")
    c = _Correlator(rec, tpl)
    m = len(tpl)
    # first on envelopes averaged over COARSE frames (a peak can be a frame
    # wide, so the coarse look must not skip frames: it smooths them), then
    # at every frame near what comes close there
    rough = _Correlator(_average(rec), _average(tpl))
    scores = {}
    for g in range(max(rough.frames, 0)):
        if rough.at(g) >= match - 0.25:
            for j in range(max(0, (g - 1) * COARSE), min(c.frames, (g + 2) * COARSE)):
                if j not in scores:
                    scores[j] = c.at(j)
    plays = []
    for k in sorted(scores):
        score = scores[k]
        if score < match:
            continue
        near = [scores[j] for j in range(max(0, k - m + 1), k + m) if j in scores]
        if score == max(near) and (not plays or k - plays[-1][0] >= m):
            plays.append((k, score))
    return ([(round(k / RATE, 3), round(s, 3)) for k, s in plays], m / RATE,
            len(rec) / RATE)


def cut_marker(path, start, length, folder):
    """The sound of `path` from `start` for `length` seconds, as a WAV file
    in `folder`: a marker taken from the recording itself."""
    if length < 1:
        raise OncemoreError("the marker lasts a second or more")
    tools.require(["ffmpeg"])
    out = os.path.join(folder, "marker.wav")
    p = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y",
                        "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", path,
                        "-vn", "-ac", "1", "-ar", "16000", out],
                       capture_output=True, text=True, errors="replace", timeout=600)
    if p.returncode != 0 or not os.path.isfile(out) or os.path.getsize(out) < 16000:
        raise OncemoreError(f"cannot take {length:g} s of sound at {_clock(start)} from {path}",
                            hint="Is the time inside the recording?",
                            details={"output": tools.tail(p.stderr)})
    return out


def plan(path, names, seconds=5.0, noise=-40.0, preroll=1.0, marker=None, match=0.6,
         marker_at="start", marker_from=None, marker_length=8.0):
    """{"chapters", "names", "silences" or "markers", "duration"} for
    `names`, or an OncemoreError listing what was found when the number of
    parts does not fit. With `marker` (a sound file), an act starts at each
    play of it (`marker_at` "start", or "end": after it), else after each
    silence. With `marker_from` (seconds), the marker is the recording's own
    sound from there, `marker_length` seconds long: one play of the jingle,
    found by ear, with no other file needed."""
    if marker_from is not None:
        tmp = tempfile.mkdtemp(prefix="oncemore-marker-")
        try:
            return plan(path, names, seconds, noise, preroll,
                        cut_marker(path, float(marker_from), float(marker_length), tmp),
                        match, marker_at)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    if marker:
        plays, length, duration = marker_plays(path, marker, match)
        starts = [0.0] + [round(t + (length if marker_at == "end" else 0), 3)
                          for t, _ in plays
                          if (t if marker_at == "start" else t + length) > EDGE]
        if len(starts) != len(names):
            listed = ", ".join(f"{_clock(t)} ({s:.2f})" for t, s in plays) or "none"
            more = len(starts) > len(names)
            raise OncemoreError(
                f"{len(names)} name(s) but {len(starts)} part(s) at the plays of the marker "
                f"(a match of {match:g} or more); plays: {listed}",
                hint=("Fewer parts: a higher --match (e.g. 0.8)." if more else
                      "More parts: a lower --match (e.g. 0.45), or a shorter marker clip.")
                + " Or put right the list (a name for the part before the first play).",
                details={"markers": [{"start": t, "score": s} for t, s in plays],
                         "parts": starts, "names": len(names)})
        return {"chapters": starts, "names": list(names), "duration": duration,
                "markers": [{"start": t, "score": s} for t, s in plays]}
    found, duration = silences(path, seconds, noise)
    starts = act_starts(found, duration, preroll)
    if len(starts) != len(names):
        listed = ", ".join(f"{_clock(s)}-{_clock(e)}" for s, e in found) or "none"
        more = len(starts) > len(names)
        raise OncemoreError(
            f"{len(names)} name(s) but {len(starts)} part(s) between silences of "
            f"{seconds:g} s or more (quieter than {noise:g} dB); silences: {listed}",
            hint=("Fewer parts: a longer --silence, or a lower --noise (e.g. -50)."
                  if more else
                  "More parts: a shorter --silence, or a higher --noise (e.g. -30)."
                  ) + " Or put right the list (a name for the part before the first act).",
            details={"silences": [{"start": s, "end": e} for s, e in found],
                     "parts": starts, "names": len(names)})
    return {"chapters": starts, "names": list(names), "duration": duration,
            "silences": [{"start": s, "end": e} for s, e in found]}


def _clock(t):
    t = int(round(t))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}"


def _width(text, size, squeeze):
    """The menu pixels (720-wide grid) `text` takes at `size`, as the menu
    font measured: a full em for CJK and other wide characters, a quarter
    for a space, about 0.6 for the rest, drawn on the picture as shown and
    squeezed into the grid by `squeeze` (720 / the shown width)."""
    em = sum(1.0 if ord(ch) > 0x2E7F else 0.25 if ch == " " else 0.62 for ch in text)
    return em * size * squeeze


def _fit(text, width, size, squeeze):
    if _width(text, size, squeeze) <= width:
        return text
    while text and _width(text + "...", size, squeeze) > width:
        text = text[:-1]
    return text.rstrip() + "..."


def menu(menu_id, title_id, names, heading, height=480, aspect="16:9"):
    """A menu of text buttons, one a name in order (two columns of six a
    page, pages turned with PREV / NEXT), each playing its chapter, and
    PLAY ALL from the start."""
    k = height / 480
    a, b = (int(n) for n in aspect.split(":"))
    squeeze = 720 / (height * a / b)
    pages = max(1, -(-len(names) // PER_PAGE))
    dy = round(46 * k)
    dy += dy % 2
    top, size, col_w = round(110 * k), 24, 300
    buttons, texts = [], [{"text": heading, "x": 60, "y": round(40 * k), "size": 36}]
    for i, name in enumerate(names):
        p, slot = divmod(i, PER_PAGE)
        col, row = divmod(slot, PER_PAGE // 2)
        label = _fit(f"{i + 1:02d}  {name}", col_w, size, squeeze)
        b = {"id": f"act{i + 1}", "label": label, "x": 60 + col * 320, "y": top + row * dy,
             "size": size, "action": f"chapter:{title_id}:{i + 1}"}
        if pages > 1:
            b["page"] = p + 1
        buttons.append(b)
    nav_y = round(410 * k)
    buttons.append({"id": "playall", "label": "PLAY ALL", "x": 60, "y": nav_y, "size": size,
                    "action": f"title:{title_id}"})
    if pages > 1:
        buttons.append({"id": "prev", "label": "PREV", "x": 440, "y": nav_y, "size": size,
                        "action": "page:prev"})
        buttons.append({"id": "next", "label": "NEXT", "x": 560, "y": nav_y, "size": size,
                        "action": "page:next"})
        for p in range(1, pages + 1):
            texts.append({"text": f"{p} / {pages}", "x": 600, "y": round(40 * k) + 8,
                          "size": 20, "page": p})
    out = {"id": menu_id, "background_color": "#101820", "highlight_color": "#FFD400",
           "select_color": "#FF5A00", "texts": texts, "buttons": buttons}
    if pages > 1:
        out["pages"] = pages
    return out


def apply(data, title_id, result, menu_id="program", heading=None):
    """Write `result` (from plan) into the project JSON `data`: the title's
    chapters with their names, the menu of names (replacing a menu of the
    same id), the title back to that menu when it ends, and the disc to
    start on it when nothing else is set."""
    from .project import STANDARDS
    title = next((t for t in data.get("titles", []) if t.get("id") == title_id), None)
    if title is None:
        raise OncemoreError(f"no title {title_id!r} in the project")
    title["chapters"] = [{"time": t, "name": n[:60]}
                         for t, n in zip(result["chapters"], result["names"])]
    disc = data.setdefault("disc", {})
    height = STANDARDS[disc.get("standard", "NTSC")][1]
    m = menu(menu_id, title_id, result["names"],
             heading or disc.get("label", "PROGRAM").replace("_", " "), height,
             disc.get("aspect", "16:9"))
    menus = [x for x in data.setdefault("menus", []) if x.get("id") != menu_id]
    data["menus"] = [m] + menus
    title.setdefault("end_action", f"menu:{menu_id}")
    disc.setdefault("first_play", f"menu:{menu_id}")
    return data
