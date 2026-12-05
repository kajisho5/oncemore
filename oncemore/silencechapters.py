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

# (ffmpeg writes a time near 0 in e-notation: "silence_start: 4.16667e-05")
_NUM = r"(-?[0-9.]+(?:[eE][-+]?[0-9]+)?)"
_START = re.compile(r"silence_start:\s*" + _NUM)
_END = re.compile(r"silence_end:\s*" + _NUM + r"\s*\|\s*silence_duration:\s*" + _NUM)
_TIME = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")
_DURATION = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")

PER_PAGE = 12          # two columns of six
MAX_NAMES = 99         # chapters a title holds
BANDS = (125, 250, 500, 1000, 2000, 4000)    # octave bands (Hz) of the envelopes
RATE = 10              # envelope values a second
COARSE = 3             # frames between the first look at the correlation
EDGE = 1.0             # seconds: a silence this close to either end bounds no act
FLOOR = 1e-6           # the least band energy (-60 dB): below it is no sound
QUIET = -60            # dB: quieter than this at a marker's ends is no part of it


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
    # the length of the sound: where ffmpeg's reading of it ended (the last
    # progress time), not the container's duration, which a longer picture or
    # a file streamed without one gets wrong (else that, if no progress)
    m = (_TIME.findall(p.stderr) or [None])[-1]
    if m is None:
        h = _DURATION.search(p.stderr)
        m = h.groups() if h else None
    duration = (int(m[0]) * 3600 + int(m[1]) * 60 + float(m[2])) if m else None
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


def envelope(path, trim=False):
    """[(dB of each band)] of `path`, RATE a second; with `trim`, from its
    first sound to its last (a jingle exported with a second of nothing
    before or after it: cut off before the envelope, which would smear the
    edge a second each way)."""
    tools.require(["ffmpeg"])
    n = len(BANDS)
    cut = (f"silenceremove=start_periods=1:start_threshold={QUIET}dB,areverse,"
           f"silenceremove=start_periods=1:start_threshold={QUIET}dB,areverse,"
           if trim else "")
    graph = [f"[0:a]aformat=channel_layouts=mono,{cut}aresample=16000,asplit={n}"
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
    # (the resampler rings a decaying energy below 0: those values, and any
    # quieter than FLOOR, are FLOOR, not a -100 dB dip in sound that plays)
    return [[10 * math.log10(max(x, FLOOR)) for x in a[i:i + n]]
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
    rec, tpl = envelope(path), envelope(marker, trim=True)
    if len(tpl) < RATE:
        raise OncemoreError(f"{marker}: the marker has less than a second of sound")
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
    # (a second of 16 kHz 16-bit mono at least, after the 44-byte header)
    if p.returncode != 0 or not os.path.isfile(out) or os.path.getsize(out) < 44 + 32000:
        raise OncemoreError(f"less than a second of sound at {_clock(start)} in "
                            f"{os.path.basename(path)}",
                            hint="Is the time inside the recording, a second or more before its end?",
                            details={"output": tools.tail(p.stderr)})
    return out


def clean(names):
    """The names on one line each (a cell with a line break in it, Alt+Enter
    in Excel, would make a label of two lines); an empty name is refused, not
    dropped, so the count stays the list's."""
    out = [" ".join(str(n).split()) for n in names]
    if not out:
        raise OncemoreError("no names")
    if not all(out):
        raise OncemoreError(f"name {out.index('') + 1} is empty",
                            hint="Write a name on each line, or take the empty one out.")
    return out


def sound_of(title):
    """The file whose sound is read for a title: its first audio track's own
    file when it has one (a separate recorder), else the title's video."""
    tracks = title.get("audio_tracks") or []
    return (tracks[0].get("source") if tracks and isinstance(tracks[0], dict) else None) \
        or title["source"]


def _check_count(names):
    if len(names) > MAX_NAMES:
        raise OncemoreError(f"{len(names)} names: a title holds at most {MAX_NAMES} chapters",
                            hint="Split the recording into two titles, and the list with it.")


def plan(path, names, seconds=5.0, noise=-40.0, preroll=1.0, marker=None, match=0.6,
         marker_at="start", marker_from=None, marker_length=8.0):
    """{"chapters", "names", "silences" or "markers", "duration"} for
    `names`, or an OncemoreError listing what was found when the number of
    parts does not fit. With `marker` (a sound file), an act starts at each
    play of it (`marker_at` "start", or "end": after it), else after each
    silence. With `marker_from` (seconds), the marker is the recording's own
    sound from there, `marker_length` seconds long: one play of the jingle,
    found by ear, with no other file needed."""
    names = clean(names)
    _check_count(names)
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
        # (a part starting within EDGE of either end is none)
        starts = [0.0] + [round(t + (length if marker_at == "end" else 0), 3)
                          for t, _ in plays
                          if EDGE < (t if marker_at == "start" else t + length)
                          < (duration or float("inf")) - EDGE]
        if len(starts) != len(names):
            listed = ", ".join(f"{_clock(t)} ({s:.2f})" for t, s in plays) or "none"
            more = len(starts) > len(names)
            raise OncemoreError(
                f"{len(names)} name(s) but {len(starts)} part(s) at the plays of the marker "
                f"(a match of {match:g} or more); plays: {listed}",
                hint=("Fewer parts: a higher --match (e.g. 0.8)." if more else
                      "More parts: a lower --match (e.g. 0.45).")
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


def page_ids(menu_id, pages):
    """The ids of the menus of a list of names: the first page is `menu_id`,
    page n is <menu_id>-n."""
    return [menu_id if p == 1 else f"{menu_id}-{p}" for p in range(1, pages + 1)]


def is_page(mid, menu_id):
    """Whether `mid` is `menu_id` or one of its pages <menu_id>-n (2 to 9)."""
    # (a list of 99 names is 9 pages: a menu "program-2025" is not one)
    return re.fullmatch(re.escape(menu_id) + r"(-[2-9])?", mid) is not None


def menu(menu_id, title_id, names, heading, height=480, aspect="16:9"):
    """The menus of text buttons, one a name in order, each playing its
    chapter, and PLAY ALL from the start: a menu a page of twelve (two
    columns of six), turned with PREV / NEXT (DECISIONS §149: a menu a page,
    as a menu holds at most 36 buttons; a list of 99 names is 9 pages)."""
    k = height / 480
    a, b = (int(n) for n in aspect.split(":"))
    squeeze = 720 / (height * a / b)
    pages = max(1, -(-len(names) // PER_PAGE))
    ids = page_ids(menu_id, pages)
    dy = round(46 * k)
    dy += dy % 2
    top, size, col_w = round(110 * k), 24, 300
    nav_y = round(410 * k)
    out = []
    for p in range(pages):
        # (the heading short of the page number "1 / 2" at x 600)
        texts = [{"text": _fit(heading, 520 if pages > 1 else 600, 36, squeeze),
                  "x": 60, "y": round(40 * k), "size": 36}]
        buttons = []
        for slot, name in enumerate(names[p * PER_PAGE:(p + 1) * PER_PAGE]):
            i = p * PER_PAGE + slot
            col, row = divmod(slot, PER_PAGE // 2)
            label = _fit(f"{i + 1:02d}  {name}", col_w, size, squeeze)
            buttons.append({"id": f"act{i + 1}", "label": label, "x": 60 + col * 320,
                            "y": top + row * dy, "size": size,
                            "action": f"chapter:{title_id}:{i + 1}"})
        buttons.append({"id": "playall", "label": "PLAY ALL", "x": 60, "y": nav_y,
                        "size": size, "action": f"title:{title_id}"})
        if pages > 1:
            # (PREV from the first page goes to the last, NEXT from the last to the first)
            buttons.append({"id": "prev", "label": "PREV", "x": 440, "y": nav_y, "size": size,
                            "action": f"menu:{ids[p - 1]}"})
            buttons.append({"id": "next", "label": "NEXT", "x": 560, "y": nav_y, "size": size,
                            "action": f"menu:{ids[(p + 1) % pages]}"})
            texts.append({"text": f"{p + 1} / {pages}", "x": 600, "y": round(40 * k) + 8,
                          "size": 20})
        out.append({"id": ids[p], "background_color": "#101820", "highlight_color": "#FFD400",
                    "select_color": "#FF5A00", "texts": texts, "buttons": buttons})
    return out


def menu_id_for(data, title_id):
    """The menu of names of a title: "program", unless that is another
    title's (a project of two recordings), then program_<title>."""
    def plays(m):
        return {b.get("action", "").split(":")[1] for b in m.get("buttons") or []
                if b.get("action", "").startswith("chapter:")}
    other = next((m for m in data.get("menus") or [] if m.get("id") == "program"), None)
    if other is None or not plays(other) or plays(other) == {title_id}:
        return "program"
    return f"program_{title_id}"[:38]


def apply(data, title_id, result, menu_id=None, heading=None):
    """Write `result` (from plan) into the project JSON `data`: the title's
    chapters with their names, the menus of names (replacing the menus of
    an earlier list, `menu_id` and its pages <menu_id>-n, where they were;
    new ones after the project's own menus, so its first menu stays the
    disc's root menu), the title back to the first when it ends, and the
    disc to start on it when nothing else is set. Links to a page an earlier,
    longer list had and this one has not go to the first page."""
    menu_id = menu_id or menu_id_for(data, title_id)
    from .project import STANDARDS
    _check_count(result["names"])
    title = next((t for t in data.get("titles", []) if t.get("id") == title_id), None)
    if title is None:
        raise OncemoreError(f"no title {title_id!r} in the project")
    title["chapters"] = [{"time": t, "name": n[:60]}
                         for t, n in zip(result["chapters"], result["names"])]
    disc = data.setdefault("disc", {})
    height = STANDARDS[disc.get("standard", "NTSC")][1]
    made = menu(menu_id, title_id, result["names"],
                heading or disc.get("label", "PROGRAM").replace("_", " "), height,
                disc.get("aspect", "16:9"))
    old = data.setdefault("menus", [])
    at = next((i for i, x in enumerate(old) if is_page(x.get("id", ""), menu_id)), len(old))
    gone = {x["id"] for x in old if is_page(x.get("id", ""), menu_id)} - {m["id"] for m in made}
    keep = [x for x in old if not is_page(x.get("id", ""), menu_id)]
    data["menus"] = keep[:at] + made + keep[at:]

    def relink(v):
        if isinstance(v, str) and v.startswith("menu:") and v.split(":")[1] in gone:
            return f"menu:{menu_id}"
        if isinstance(v, list):
            return [relink(x) for x in v]
        if isinstance(v, dict):
            return {k: relink(x) for k, x in v.items()}
        return v
    if gone:
        data.update(relink({k: v for k, v in data.items()}))
    title.setdefault("end_action", f"menu:{menu_id}")
    disc.setdefault("first_play", f"menu:{menu_id}")
    result["menu_id"] = menu_id
    return data
