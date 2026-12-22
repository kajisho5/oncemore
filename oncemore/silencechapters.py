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

With the jingle, an act it does not play before can never be found: its
name is marked "no attack" (`no_attack`), left out of the count and of
the chapters, and returned unplaced, to be set by hand (Task 22).
"""

import array
import json
import math
import operator
import os
import re
import shutil
import subprocess
import tempfile
import types
import unicodedata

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
MAX_ID = 100           # characters of a menu id (the schema's id; DECISIONS §310)
FLOOR = 1e-6           # the least band energy (-60 dB): below it is no sound
QUIET = -60            # dB: quieter than this at a marker's ends is no part of it,
BELOW = 30             # nor what is this much quieter than its loudest (a hall's noise)


def _run(cmd, *, text=False, timeout=None):
    """subprocess.run(cmd, capture_output=True), with the program started
    through tools.popen: when the current CancelToken is cancelled (the
    app's dialog closed while the recording is read; DECISIONS §204) the
    program is stopped and Cancelled is raised. With no token, as before."""
    kw = {"text": True, "errors": "replace"} if text else {}
    p = tools.popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, **kw)
    try:
        out, err = p.communicate(timeout=timeout)
    except BaseException:
        tools.stop(p, 0)
        tools.finished(p)
        raise
    tools.finished(p)
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


def silences(path, seconds=5.0, noise=-40.0, stream=0):
    """[(start, end)] of the stretches of `path` (its audio `stream`) quieter than `noise` dB for
    at least `seconds`, and the file's duration."""
    if seconds <= 0:
        raise ValueError("the silence lasts more than 0 seconds")
    tools.require(["ffmpeg"])
    cmd = [tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-i", path, "-map", f"0:a:{stream}",
           "-af", f"silencedetect=noise={noise:g}dB:d={seconds:g}", "-f", "null", "-"]
    p = _run(cmd, text=True, timeout=7200)
    if p.returncode != 0:
        _check_sound(path, stream)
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


def check_edge(edge, what="edge"):
    """`edge` (seconds) as a number from 0 (no longest: an edge past the
    recording's middle leaves only the first act; §316), or OncemoreError;
    `what` names it ("edge", "start edge" or "end edge")."""
    try:
        edge = float(edge)
    except (TypeError, ValueError):
        raise OncemoreError(f"the {what} is a number of seconds") from None
    if not 0 <= edge < float("inf"):
        raise OncemoreError(f"the {what} {edge:g} s is not a number of seconds from 0",
                            hint="How close to the start (or the end) of the recording a "
                                 "pause or a jingle starts no act (default 1).")
    return edge


def edges(edge=EDGE, edge_start=None, edge_end=None):
    """(start, end): how close to the recording's start and to its end a
    pause or a jingle starts no act; each `edge` unless given (§180)."""
    return (check_edge(edge if edge_start is None else edge_start,
                       "edge" if edge_start is None else "start edge"),
            check_edge(edge if edge_end is None else edge_end,
                       "edge" if edge_end is None else "end edge"))


def _ends_said(start, end):
    """What a mismatch says of the edges, when they are not the default."""
    if start == end:
        return f"; within {start:g} s of either end none counts" if start != EDGE else ""
    return f"; within {start:g} s of the start and {end:g} s of the end none counts"


def act_starts(found, duration, preroll=1.0, edge=EDGE, edge_end=None):
    """The start of each act: 0, then the end of each silence (less
    `preroll`, at most half the silence), leaving out a silence that begins
    within `edge` seconds of the start or runs to within `edge_end` (or
    `edge`) of the end."""
    edge_end = edge if edge_end is None else edge_end
    starts = [0.0]
    for s, e in found:
        if s <= edge or (duration is not None and e >= duration - edge_end):
            continue
        starts.append(round(max(s + (e - s) / 2, e - preroll), 3))
    return starts


def envelope(path, trim=False, stream=0, marker=None):
    """[(dB of each band)] of `path`, RATE a second. A marker (`marker`, or
    `trim`) to its very end; with `trim`, from its first sound to its last
    (a jingle exported with a second of nothing before or after it, or cut
    from the recording a second early, the hall's noise in that second:
    cut off before the envelope, which would smear the edge a second each
    way)."""
    if not (trim or marker):
        return _envelope(path, stream)
    # a marker: its sound (trimmed) first, so that its length is known, then
    # its envelope with silence after it, cut back to that length (the
    # filters hold back their last second: a short chime had none)
    tmp = tempfile.mkdtemp(prefix="oncemore-envelope-")
    try:
        cut = os.path.join(tmp, "sound.wav")
        quiet = QUIET
        if trim:
            # (by its own loudness: where the chapter falls is not the hall's)
            p = _run([tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-i", path,
                      "-map", f"0:a:{stream}", "-af", "volumedetect", "-f", "null", "-"], text=True, timeout=600)
            peak = re.search(r"max_volume:\s*(-?[0-9.]+) dB", p.stderr)
            if peak:
                quiet = max(QUIET, float(peak.group(1)) - BELOW)
        p = _run([tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", path,
                  "-map", f"0:a:{stream}", "-af", "aformat=channel_layouts=mono" + (
                      f",silenceremove=start_periods=1:start_threshold={quiet:g}dB,"
                      f"areverse,silenceremove=start_periods=1:start_threshold={quiet:g}dB,"
                      "areverse" if trim else ""),
                  "-ar", "16000", "-c:a", "pcm_s16le", cut], timeout=600)
        if p.returncode != 0 or not os.path.isfile(cut):
            _check_sound(path, stream)
            raise OncemoreError(f"cannot read the sound of {path}",
                                details={"output": tools.tail(p.stderr.decode(errors="replace"))})
        frames = round((os.path.getsize(cut) - 44) / 32000 * RATE)
        return _envelope(cut, 0, pad=True)[:frames]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _envelope(path, stream=0, pad=False):
    tools.require(["ffmpeg"])
    n = len(BANDS)
    graph = [f"[0:a:{stream}]aformat=channel_layouts=mono,{'apad=pad_dur=3,' if pad else ''}"
             f"aresample=16000,asplit={n}" + "".join(f"[s{i}]" for i in range(n))]
    for i, f in enumerate(BANDS):
        graph.append(f"[s{i}]bandpass=f={f}:width_type=o:w=1,aeval=val(0)*val(0),"
                     f"lowpass=f={RATE / 2:g},aresample={RATE},"
                     f"aformat=sample_fmts=flt:sample_rates={RATE}:channel_layouts=mono[e{i}]")
    graph.append("".join(f"[e{i}]" for i in range(n)) + f"amerge=inputs={n}[out]")
    p = _run([tools.find("ffmpeg"), "-v", "error", "-nostdin", "-i", path, "-vn",
              "-filter_complex", ";".join(graph), "-map", "[out]", "-f", "f32le", "-"], timeout=7200)
    if p.returncode != 0:
        _check_sound(path, stream)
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


def marker_plays(path, marker, match=0.6, stream=0, trim=True, shown=None):
    """[(start, score)] of each play of `marker` in `path`, and the length of
    the marker and the duration of the recording (seconds). The silence at
    the marker's ends is left out (`trim`); messages name it as `shown`."""
    rec, tpl = envelope(path, stream=stream), envelope(marker, trim=trim, marker=True)
    if len(tpl) < RATE:
        raise OncemoreError(f"{shown or marker}: the marker has less than a second of sound",
                            hint="A jingle a second long or more, its first sound at its start.")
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


def cut_marker(path, start, length, folder, stream=0):
    """The sound of `path` from `start` for `length` seconds, as a WAV file
    in `folder`: a marker taken from the recording itself."""
    if length < 1:
        raise OncemoreError("the jingle lasts a second or more")
    tools.require(["ffmpeg"])
    out = os.path.join(folder, "marker.wav")
    p = _run([tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y",
              "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", path,
              "-map", f"0:a:{stream}", "-ac", "1", "-ar", "16000", out], text=True, timeout=600)
    # (a second of 16 kHz 16-bit mono at least, after the 44-byte header)
    if p.returncode != 0 or not os.path.isfile(out) or os.path.getsize(out) < 44 + 32000:
        _check_sound(path, stream)
        raise OncemoreError(f"less than a second of sound at {_clock(start)} in "
                            f"{os.path.basename(path)}",
                            hint="Is the time inside the recording, a second or more before its end?",
                            details={"output": tools.tail(p.stderr)})
    return out


_INVISIBLE = re.compile("[\u200b-\u200d\u2060\ufeff]")


def clean(names):
    """The names on one line each (a cell with a line break in it, Alt+Enter
    in Excel, would make a label of two lines); an empty name is refused, not
    dropped, so the count stays the list's."""
    # (a zero-width space copied from a web page: invisible in the message
    # that refused it, so taken out; §155)
    out = [" ".join(_INVISIBLE.sub("", str(n)).split()) for n in names]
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


def stream_of(title):
    """Which audio stream of sound_of(title) is the title's sound: its first
    audio track's `stream` (the mixer's feed on the second stream, say)."""
    tracks = title.get("audio_tracks") or []
    return int(tracks[0].get("stream") or 0) if tracks and isinstance(tracks[0], dict) else 0


def _check_count(names):
    if len(names) > MAX_NAMES:
        raise OncemoreError(f"{len(names)} names: a title holds at most {MAX_NAMES} chapters",
                            hint="Split the recording into two titles, and the list with it.")


def check_no_attack(no_attack, names, first_at_play=False):
    """The "no attack" marks, sorted without doubles: 0-based indexes into
    `names` of acts the jingle does not play before, so no part is looked
    for at them. The first name is the recording start (a chapter is
    always there), so index 0 is refused, as is anything not a name's
    index; with `first_at_play` the first name is at the first play like
    the others, so it can be marked too, but not every name
    (DECISIONS §225)."""
    marks = []
    low = 0 if first_at_play else 1
    for i in no_attack or ():
        if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(names):
            raise OncemoreError(f'"no attack" mark {i!r} is not the index of a name',
                                hint=f"A whole number from {low} to {len(names) - 1} "
                                     "(0-based: the second name is 1).")
        if i == 0 and not first_at_play:
            raise OncemoreError('the first name cannot be marked "no attack"',
                                hint="The first act starts at the recording's start, "
                                     "jingle or none.")
        marks.append(i)
    marks = sorted(set(marks))
    if marks and len(marks) == len(names):
        raise OncemoreError('every name is marked "no attack"',
                            hint="At least one act is at a play of the jingle.")
    return marks


def _check_sound(path, stream):
    """(ffmpeg failed to read it) A recording with no sound (a camera's file
    with the microphone off), or fewer audio streams than the title's track asks for, said as that,
    not as ffmpeg's "matches no streams"."""
    tools.require(["ffprobe"])
    p = _run([tools.find("ffprobe"), "-v", "error", "-select_streams", "a",
              "-show_entries", "stream=index", "-of", "csv=p=0", path], text=True, timeout=600)
    if p.returncode != 0:
        return                          # (not a media file: ffmpeg's error says)
    count = len(p.stdout.split())
    if count <= stream:
        raise OncemoreError(
            f"{os.path.basename(path)} has no sound" if not count else
            f"{os.path.basename(path)} has {count} audio stream(s); the title's sound is "
            f"stream {stream + 1}",
            hint="Chapters from pauses or a jingle are found in the sound: use the "
                 "recording with its sound, or give the title its separate sound file.")


def plan(path, names, seconds=5.0, noise=-40.0, preroll=1.0, marker=None, match=0.6,
         marker_at="start", marker_from=None, marker_length=8.0, stream=0, _cut=None,
         edge=EDGE, edge_start=None, edge_end=None, no_attack=(), first_at_play=False):
    """{"chapters", "names", "silences" or "markers", "duration"} for
    `names`, or an OncemoreError listing what was found when the number of
    parts does not fit. With `marker` (a sound file), an act starts at each
    play of it (`marker_at` "start", or "end": after it), else after each
    silence. With `marker_from` (seconds), the marker is the recording's own
    sound from there, `marker_length` seconds long: one play of the jingle,
    found by ear, with no other file needed. `stream`: which of the
    file's audio streams is read. `edge` (seconds, 0 or more): a pause or a
    play this close to either end of the recording starts no act;
    `edge_start` and `edge_end`, when given, set the start's and the end's
    apart (DECISIONS §162, §180). They are in the result ("edge_start",
    "edge_end", and "edge" when they are the same) and in what a mismatch
    says. `no_attack` (the jingle ways only): 0-based indexes of names the
    jingle does not play before; those names are expected at no play, left
    out of the chapters, and returned in "unplaced" ([{"index", "name"}],
    in list order), to be placed by hand (Task 22). `first_at_play` (the
    jingle ways only): the first name is at the first play, not at the
    recording's start; the part before it is a chapter with no name and no
    button ("head": True in the result; DECISIONS §225)."""
    names = clean(names)
    _check_count(names)
    jingle = bool(marker or marker_from is not None)
    if first_at_play and not jingle:
        raise OncemoreError("the first name at the first play is only for the jingle ways",
                            hint="Chapters at pauses start at the recording's start.")
    # ("no attack" marks: the jingle ways only; the silence way counts
    # every act, so a mark there is a mistake, said as one)
    if no_attack and not (marker or marker_from is not None):
        raise OncemoreError('"no attack" marks are only for the jingle ways',
                            hint="Chapters at pauses count every act: take the marks out, "
                                 "or find the acts by the jingle (--marker).")
    no_attack = check_no_attack(no_attack, names, first_at_play)
    if first_at_play and len(names) - len(no_attack) + 1 > MAX_NAMES:
        raise OncemoreError(f"{len(names) - len(no_attack)} names after the part before the "
                            f"first play: a title holds at most {MAX_NAMES} chapters",
                            hint="Split the recording into two titles, and the list with it.")
    first, last = edges(edge, edge_start, edge_end)
    # (said in a mismatch when it is not the default)
    ends = _ends_said(first, last)
    said = {"edge": first if first == last else None, "edge_start": first, "edge_end": last}
    if marker_from is not None:
        tmp = tempfile.mkdtemp(prefix="oncemore-marker-")
        try:
            return plan(path, names, seconds, noise, preroll,
                        cut_marker(path, float(marker_from), float(marker_length), tmp, stream),
                        match, marker_at, stream=stream, edge_start=first, edge_end=last,
                        no_attack=no_attack, first_at_play=first_at_play,
                        _cut=f"the {float(marker_length):g} s at {_clock(float(marker_from))} "
                             f"in {os.path.basename(path)}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    if marker:
        plays, length, duration = marker_plays(path, marker, match, stream,
                                               shown=_cut)
        # (a part starting within `edge` of either end is none)
        # (with `first_at_play`, the recording's start is no name's: the
        # first name is at the first play; §225)
        starts = ([] if first_at_play else [0.0]) + [
                  round(t + (length if marker_at == "end" else 0), 3)
                          for t, _ in plays
                          if first < (t if marker_at == "start" else t + length)
                          < (duration or float("inf")) - last]
        # (a marked name is expected at no play: fewer parts than names)
        expected = len(names) - len(no_attack)
        if len(starts) != expected:
            listed = ", ".join(f"{_clock(t)} ({s:.2f})" for t, s in plays) or "none"
            more = len(starts) > expected
            raise OncemoreError(
                f"{len(names)} name(s)"
                + (f", {len(no_attack)} marked no attack ({expected} expected)" if no_attack
                   else "")
                + (", the first at the first play" if first_at_play else "")
                + f" but {len(starts)} part(s) at the plays of the marker "
                f"(a match of {match:g} or more); plays: {listed}{ends}",
                hint=("Fewer parts: a higher --match (e.g. 0.8)." if more else
                      "More parts: a lower --match (e.g. 0.45).")
                + (" Or put right the list (the part before the first play has no name)."
                   if first_at_play else
                   " Or put right the list (a name for the part before the first play)."),
                details={"markers": [{"start": t, "score": s} for t, s in plays],
                         "parts": starts, "names": len(names), "expected": expected,
                         "no_attack": list(no_attack), "first_at_play": bool(first_at_play),
                         **said})
        marked = set(no_attack)
        return {"chapters": starts,
                "names": [n for i, n in enumerate(names) if i not in marked],
                "duration": duration,
                "markers": [{"start": t, "score": s} for t, s in plays],
                # (the marked names, for the person to place by hand)
                "unplaced": [{"index": i, "name": names[i]} for i in no_attack],
                # (the part before the first play: a chapter with no name)
                "head": bool(first_at_play), **said}
    found, duration = silences(path, seconds, noise, stream)
    starts = act_starts(found, duration, preroll, first, last)
    if len(starts) != len(names):
        listed = ", ".join(f"{_clock(s)}-{_clock(e)}" for s, e in found) or "none"
        more = len(starts) > len(names)
        raise OncemoreError(
            f"{len(names)} name(s) but {len(starts)} part(s) between silences of "
            f"{seconds:g} s or more (quieter than {noise:g} dB); silences: {listed}{ends}",
            hint=("Fewer parts: a longer --silence, or a lower --noise (e.g. -50)."
                  if more else
                  "More parts: a shorter --silence, or a higher --noise (e.g. -30); with "
                  "applause or room noise in the pauses and the same music before each "
                  "act, chapters at that music (--marker)."
                  ) + " Or put right the list (a name for the part before the first act).",
            details={"silences": [{"start": s, "end": e} for s, e in found],
                     "parts": starts, "names": len(names), **said})
    return {"chapters": starts, "names": list(names), "duration": duration,
            "silences": [{"start": s, "end": e} for s, e in found], **said}


def _clock(t):
    t = int(round(t))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}"


def _width(text, size, squeeze, font=None):
    """The menu pixels (720-wide grid) `text` takes at `size`: with `font`
    (fontfaces.Font) at its own advances, else as the menu font measured
    for CJK (a full em for CJK and other wide characters, a quarter for a
    space, about 0.6 for the rest, which capitals overrun); drawn on the
    picture as shown and squeezed into the grid by `squeeze` (720 / the
    shown width)."""
    if font is not None:
        return font.offsets(text, size)[1] * squeeze
    em = sum(1.0 if ord(ch) > 0x2E7F else 0.25 if ch == " " else 0.62 for ch in text)
    return em * size * squeeze


def _cut_to(text, room, size, squeeze, font=None):
    """`text` up to the first of its characters that end past `room`, and
    one more: a longer start is as much too wide (§310: a name of any length
    is fitted in a moment, not cut a character at a time)."""
    lo, hi = 1, len(text)
    while lo < hi:
        mid = (lo + hi) // 2
        if _width(text[:mid], size, squeeze, font) > room:
            hi = mid
        else:
            lo = mid + 1
    return text[:lo + 1]


def right_to_left(text):
    """Whether `text` starts right to left: its first letter of a strong
    direction is Hebrew, Arabic or another right-to-left script."""
    for ch in text:
        kind = unicodedata.bidirectional(ch)
        if kind in ("R", "AL"):
            return True
        if kind == "L":
            return False
    return False


def ellipsized(text, k):
    """`text` cut to its first `k` characters, with "...": after them, or,
    for a text that starts right to left, before them. drawtext lays a line
    out left to right, so "..." written after Hebrew or Arabic shows on
    the right, next to the words the text starts with; written before
    them it shows on the left, where the cut is (observed, DECISIONS
    §357)."""
    if right_to_left(text):
        return "..." + text[:k].rstrip()
    return text[:k].rstrip() + "..."


def _fill(fmt, n, name):
    """The label_format menu option filled in for name `n` (checked with
    n=1 when the options are read; a nested width such as {n:{n}{n}} grows
    with the number, so it is checked again here; §399)."""
    from .project import LabelFormatError, fill_label
    try:
        return fill_label(fmt, n=n, name=name)
    except LabelFormatError as e:
        raise OncemoreError(f"menu option label_format: {fmt!r} cannot be filled in "
                            f"for name {n} ({e})", hint="Use {n} for the number (or {n:02d}) "
                                                        "and {name} for the name.") from None


def _fit(text, width, size, squeeze, font=None):
    if _width(text, size, squeeze, font) <= width:
        return text
    rtl = right_to_left(text)
    if font is not None:
        # (every cut measured in one pass, the longest that fits taken: the
        # same label as cutting one character at a time, DECISIONS §354)
        if rtl:
            widths = font.cut_widths("..." + text, size)[3:]
        else:
            widths = font.cut_widths(text, size, "...")
        k = len(text)
        while k and widths[k] * squeeze > width:
            k -= 1
        return ellipsized(text, k)
    if len(text) > 120:
        # (past 120 characters, the most a name was before §310: first cut
        # to the start a label can show, then a character at a time)
        text = _cut_to(text, width + size, size, squeeze, font)
    k = len(text)
    while k and _width(("..." + text[:k]) if rtl else (text[:k] + "..."),
                       size, squeeze, font) > width:
        k -= 1
    return ellipsized(text, k)


def label_font(names, heading, explicit=None):
    """The menu font (fontfaces.Font) the labels are measured with; a name
    with a character no menu font draws (an emoji) is refused here, by its
    number, not when the disc is built. None when no font can be read (the
    labels are then measured as above)."""
    from . import fontfaces, menu as menu_module
    try:
        path = menu_module.find_font(explicit, heading + "".join(names) + "0123456789 ./")
    except OncemoreError as e:
        try:
            # (no font at all, or the disc's own font file missing, is
            # that error, not every name's)
            menu_module.find_font(explicit, heading + "0123456789 ./")
        except OncemoreError:
            if "no usable font" in e.message:
                return None
            raise e from None
        bad = []
        for i, n in enumerate(names):
            try:
                menu_module.find_font(explicit, n)
            except OncemoreError:
                bad.append(f"{i + 1} ({n})")
        if not bad:
            if "no usable font" in e.message:
                return None
            raise
        raise OncemoreError(
            f"name {', '.join(bad[:5])}{' ...' if len(bad) > 5 else ''} has a character "
            "no menu font draws", hint="Take it out of the list (an emoji, for one).")
    try:
        return fontfaces.font(path)
    except (OSError, fontfaces.FontError):
        return None


def heading_of(disc):
    """The heading of a menu of names: the disc's label."""
    return disc.get("label", "PROGRAM").replace("_", " ")


def check_names(data, names, heading=None):
    """Refuse a list the menu cannot show (a name with an emoji), before
    the recording is read, as writing it would (DECISIONS §155, §180). A
    name of any length is kept; the menu cuts it where it does not fit
    (DECISIONS §310)."""
    disc = data.get("disc") or {}
    names = clean(names)
    label_font(names, heading or heading_of(disc), disc.get("font"))


def page_ids(menu_id, pages):
    """The ids of the menus of a list of names: the first page is `menu_id`,
    page n is <menu_id>-n."""
    return [menu_id if p == 1 else f"{menu_id}-{p}" for p in range(1, pages + 1)]


def is_page(mid, menu_id, pages=9):
    """Whether `mid` is `menu_id` or one of its pages <menu_id>-n, n from 2
    to `pages` (and to 9 whatever `pages` is: what 1.6.4 took for a page)."""
    # (a menu "program-2025" is not one, nor "program-05": the pages of a list
    # are numbered one after another, from 2; DECISIONS §180)
    m = re.fullmatch(re.escape(menu_id) + r"(?:-([1-9][0-9]?))?", mid)
    return m is not None and (m.group(1) is None or 2 <= int(m.group(1)) <= max(9, pages))


# what a menu of names looks like, as made (DECISIONS §159)
MENU_DEFAULTS = {"playall_label": "PLAY ALL", "prev_label": "PREV", "next_label": "NEXT",
                 "label_format": "{n:02d}  {name}", "background_color": "#101820",
                 "highlight_color": "#FFD400", "select_color": "#FF5A00", "text_color": None,
                 "per_page": PER_PAGE, "columns": 2, "heading": None, "heading_size": 36}
_NUMBERS = {"per_page": (2, 24), "columns": (1, 3),      # (DECISIONS §164)
            "heading_size": (2, 48)}     # (§180: clear of the first row; 2, a text's least, §310, §316)
# pages of a list: <id>, <id>-2 ... <id>-50; 99 names at 2 a page (§180)
MAX_PAGES = -(-MAX_NAMES // 2)
MAX_ROWS = 11          # rows a column: more and the labels are under 12
_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")


def menu_options(raw):
    """The options of a menu of names (`raw`: {key: value}, as given to the
    CLI's --menu-option, the app or MCP), checked: OncemoreError names a key
    that is not one or a value it cannot take."""
    out = {}
    for k, v in (raw or {}).items():
        if k not in MENU_DEFAULTS:
            raise OncemoreError(f"menu option {k!r} is not one",
                                hint="One of " + ", ".join(sorted(MENU_DEFAULTS)) + ".")
        if k in _NUMBERS:
            lo, hi = _NUMBERS[k]
            try:
                v = int(str(v).strip()) if not isinstance(v, bool) else None
            except ValueError:
                v = None
            if v is None or not lo <= v <= hi:
                raise OncemoreError(f"menu option {k}: {raw[k]!r} is not "
                                    + ("1, 2 or 3" if k == "columns"
                                       else f"a whole number from {lo} to {hi}"))
        elif k.endswith("_color"):
            if not isinstance(v, str) or not _COLOR.fullmatch(v):
                raise OncemoreError(f"menu option {k}: {v!r} is not a colour",
                                    hint="A colour is #RRGGBB, such as #FFD400.")
            v = v.upper()
        elif k == "heading":
            # (the heading of the pages instead of the disc's label; §180)
            if not isinstance(v, str) or not v.strip() or len(v) > 60:
                raise OncemoreError(f"menu option {k}: give 1 to 60 characters")
            v = " ".join(v.split())
        else:
            if not isinstance(v, str) or not v.strip() or len(v) > 40:
                raise OncemoreError(f"menu option {k}: give 1 to 40 characters")
            if k == "label_format":
                from .project import LabelFormatError, fill_label
                try:
                    fill_label(v, n=1, name="x")
                except (KeyError, IndexError, ValueError, LabelFormatError) as e:
                    raise OncemoreError(f"menu option label_format: {v!r} cannot be filled in "
                                        f"({e})", hint="Use {n} for the number (or {n:02d}) "
                                                       "and {name} for the name.") from None
        out[k] = v
    per_page, columns = out.get("per_page", PER_PAGE), out.get("columns", 2)
    if -(-per_page // columns) > MAX_ROWS:
        raise OncemoreError(f"menu option per_page: {per_page} names in {columns} column(s) "
                            f"are more than {MAX_ROWS} rows",
                            hint="More columns, or fewer names a page.")
    return out


# a page of names inside the title-safe area (10 % in from each edge) with
# its buttons' reach (12: project.BUTTON_PAD): the left and right edges, the
# first row's top and the space the rows take, in 480 lines (DECISIONS §197)
LEFT, RIGHT = 84, 636
ROWS_TOP, ROWS_SPAN = 106, 270


def grid(per_page, columns, k=1.0):
    """Where the names of a page go: {"rows", "dy" (row pitch), "size"
    (label size), "pitch" (column pitch), "col_w" (label width)}, inside
    the title-safe area (DECISIONS §164, §197)."""
    rows = -(-per_page // columns)
    step = min(46.0, ROWS_SPAN / rows)       # (46 a row at most: the rows of 1.5)
    dy = round(step * k)
    dy += dy % 2
    pitch = (RIGHT - LEFT + 20) // columns
    # (more than nine rows: a smaller share of the pitch, so a name with
    # both "l" and "y" stays clear of the next row; DECISIONS §171)
    share = 0.52 if rows <= 9 else 0.40
    # (and a name's button, its letters and 8 above and below, clear of the
    # next row's: §197 made the rows closer)
    even = round(step) + round(step) % 2
    size = min(24, int(step * share + 0.5), int((even - 14) / 1.1))
    return {"rows": rows, "dy": dy, "size": size,
            "pitch": pitch, "col_w": pitch - 20}


_THEMED = ("background_color", "highlight_color", "select_color", "text_color")


def menu(menu_id, title_id, names, heading, height=480, aspect="16:9", font=None, options=None,
         theme=None, first=1):
    """The menus of text buttons, one a name in order, each playing its
    chapter, and PLAY ALL from the start: a menu a page of twelve (two
    columns of six), turned with PREV / NEXT (DECISIONS §149: a menu a page,
    as a menu holds at most 36 buttons; a list of 99 names is 9 pages at
    twelve, 50 at two, §180). `options` (menu_options) changes its labels,
    heading and colours, over the colours of the disc's `theme` (§163).
    `first`: the chapter the first name plays (2 when the part before the
    first play is a chapter of its own with no name; §225)."""
    o = dict(MENU_DEFAULTS, **{k: v for k, v in (theme or {}).items() if k in _THEMED})
    asked = menu_options(options)
    o.update(asked)
    # (the colours that came from the theme, recorded on the page so that a
    # theme changed later reaches them and not the person's own; §204)
    themed = {k: (theme or {})[k] for k in _THEMED if (theme or {}).get(k) and k not in asked}
    k = height / 480
    a, b = (int(n) for n in aspect.split(":"))
    squeeze = 720 / (height * a / b)
    per_page, columns = o["per_page"], o["columns"]
    pages = max(1, -(-len(names) // per_page))
    if pages > MAX_PAGES:
        least = -(-len(names) // MAX_PAGES)
        raise OncemoreError(f"{len(names)} names at {per_page} a page are {pages} pages; a list "
                            f"has at most {MAX_PAGES}",
                            hint=f"At least {least} a page.")
    ids = page_ids(menu_id, pages)
    if len(ids[-1]) > MAX_ID:
        raise OncemoreError(f"menu {ids[-1]!r}: a menu id is at most {MAX_ID} characters",
                            hint=f"A shorter menu id for {pages} pages (--menu-id).")
    heading = o["heading"] or heading
    hsize = o["heading_size"]
    g = grid(per_page, columns, k)
    dy, size, col_w = g["dy"], g["size"], g["col_w"]
    top = round(ROWS_TOP * k)
    nav_y = round(394 * k)
    # (PLAY ALL, PREV and NEXT each short of the next, NEXT ending at the
    # right edge; §197)
    next_x, prev_x = RIGHT - 90, RIGHT - 90 - 130
    out = []
    for p in range(pages):
        # (the heading short of the page number "1 / 2" at the right edge)
        texts = [{"text": _fit(heading, RIGHT - LEFT - (90 if pages > 1 else 0), hsize, squeeze,
                               font),
                  "x": LEFT, "y": round(48 * k), "size": hsize}]
        buttons = []
        for slot, name in enumerate(names[p * per_page:(p + 1) * per_page]):
            i = p * per_page + slot
            col, row = divmod(slot, g["rows"])
            label = _fit(_fill(o["label_format"], i + 1, name), col_w, size, squeeze, font)
            buttons.append({"id": f"act{i + 1}", "label": label, "x": LEFT + col * g["pitch"],
                            "y": top + row * dy, "size": size,
                            "action": f"chapter:{title_id}:{i + first}"})
        buttons.append({"id": "playall",
                        "label": _fit(o["playall_label"],
                                      prev_x - 30 - LEFT if pages > 1 else RIGHT - LEFT, size,
                                      squeeze, font), "x": LEFT, "y": nav_y,
                        "size": size, "action": f"title:{title_id}"})
        if pages > 1:
            # (PREV from the first page goes to the last, NEXT from the last to the first)
            buttons.append({"id": "prev", "label": _fit(o["prev_label"], 100, size, squeeze, font),
                            "x": prev_x, "y": nav_y, "size": size,
                            "action": f"menu:{ids[p - 1]}"})
            buttons.append({"id": "next", "label": _fit(o["next_label"], 90, size, squeeze, font),
                            "x": next_x, "y": nav_y, "size": size,
                            "action": f"menu:{ids[(p + 1) % pages]}"})
            number = f"{p + 1} / {pages}"
            texts.append({"text": number,
                          "x": RIGHT - math.ceil(_width(number, 20, squeeze, font)),
                          "y": round(48 * k) + 8, "size": 20})
        _route(buttons, pages > 1, columns, g["rows"])
        page = {"id": ids[p], "background_color": o["background_color"],
                "highlight_color": o["highlight_color"], "select_color": o["select_color"],
                "texts": texts, "buttons": buttons}
        if o["text_color"]:
            page["text_color"] = o["text_color"]
        if themed:
            page["theme_colors"] = dict(themed)
        out.append(page)
    return out


def _same(a, b):
    return (a.upper() if isinstance(a, str) else a) == (b.upper() if isinstance(b, str) else b)


def retheme(page, theme, old_theme=None, asked=()):
    """A page of names made before with the colours of a theme, given those
    of `theme` now (DECISIONS §204): each colour the page still has from the
    theme it was made with (its `theme_colors`, the record of them; on a
    page with no record, the built-in colour or `old_theme`'s, else the
    theme's now) becomes the theme's now, or the built-in one when the
    theme has none; a colour set by hand stays and is no longer the
    theme's. `asked`: colours given as options now, which are not the
    theme's either. The record is updated (and left out when empty)."""
    theme = theme or {}
    rec = page.get("theme_colors")
    rec = rec if isinstance(rec, dict) else None
    now = {}
    for k in _THEMED:
        if k in asked:
            continue
        default = MENU_DEFAULTS[k]
        if rec is not None:
            was = [rec.get(k, default)]
        else:
            was = [default] + [t[k] for t in (old_theme or {}, theme) if t.get(k)]
        if not any(_same(page.get(k), w) for w in was):
            continue                            # (the person's own colour)
        if theme.get(k):
            page[k] = theme[k]
            now[k] = theme[k]
        elif default is None:
            page.pop(k, None)
        else:
            page[k] = default
    if now:
        page["theme_colors"] = now
    else:
        page.pop("theme_colors", None)
    return page


def retheme_all(data, old_theme=None):
    """retheme() every page of names in the project JSON `data` with its
    disc's theme now: the theme changed (from `old_theme`)."""
    theme = (data.get("disc") or {}).get("theme") or {}
    for m in data.get("menus") or []:
        if any(names_of(m, t.get("id")) for t in data.get("titles") or []):
            retheme(m, theme, old_theme)
    return data


def names_of(m, title_id):
    """Whether menu `m` is a page of a list of names of `title_id`: its
    name buttons (act<n>) each playing a chapter of that title, whatever
    the menu was renamed to and whatever buttons a person added to it
    (those are kept when the list is written again; DECISIONS §155)."""
    acts = [b for b in m.get("buttons") or [] if _MADE.fullmatch(b.get("id", ""))
            and b.get("id", "").startswith("act")]
    return bool(acts) and all(
        b.get("action", "").startswith(f"chapter:{title_id}:") for b in acts)



def relabel(data, title_id, k, old, new):
    """A chapter's name changed by hand (`old` to `new`, chapter `k` of
    `title_id`) on the name buttons playing it, on the title's pages of
    names: the label made of `old` (whole, or cut short with "...") is
    made again from `new`, cut to its column as a list's labels are
    (DECISIONS §167). A label that does not hold `old` (one a person
    wrote) is left. Returns [(menu id, button id, label)] changed."""
    old, new = (old or "").strip(), (new or "").strip()
    if not new and old:
        playing = [x for m in data.get("menus") or [] if names_of(m, title_id)
                   for x in m.get("buttons") or []
                   if re.fullmatch(r"act[0-9]+", x.get("id", ""))
                   and x.get("action") == f"chapter:{title_id}:{k}"]
        if playing:
            # (an empty name would leave the button without the name it plays,
            # and nothing to find it by again; DECISIONS §171)
            raise OncemoreError(f"chapter {k + 1} has a name button; its name cannot be empty",
                                hint="Give it a name, or write the list of names again.")
    if not old or not new or old == new:
        return []
    disc = data.get("disc") or {}
    from .project import STANDARDS
    height = STANDARDS[disc.get("standard", "NTSC")][1]
    a, b = (int(n) for n in disc.get("aspect", "16:9").split(":"))
    squeeze = 720 / (height * a / b)
    pages = [m for m in data.get("menus") or [] if names_of(m, title_id)]
    acts = [x for m in pages for x in m.get("buttons") or []
            if re.fullmatch(r"act[0-9]+", x.get("id", ""))]
    # (the column width: the pitch of the list's columns, as grid makes it;
    # names all in one column are cut as two columns' are, the default)
    xs = sorted({x.get("x", LEFT) for x in acts})
    # (a list written before 1.6.7 starts at x 60, its columns 320 apart; §197)
    pitch = min((q - p for p, q in zip(xs, xs[1:])),
                default=320 if xs and xs[0] < LEFT else grid(PER_PAGE, 2)["pitch"])
    font = None
    changed = []
    for m in pages:
        for x in m.get("buttons") or []:
            if not (re.fullmatch(r"act[0-9]+", x.get("id", ""))
                    and x.get("action") == f"chapter:{title_id}:{k}"):
                continue
            label = x.get("label", "")
            # (the name whole, not inside a word a person wrote: "B" is not in
            # "Bravo!"; the last, as the name comes after the number, "01  1")
            i = next((i for i in range(len(label) - len(old), -1, -1)
                      if label.startswith(old, i) and _apart(label, i, i + len(old))), None)
            if i is not None:
                full = label[:i] + new + label[i + len(old):]
            elif label.endswith("..."):
                cut = label[:-3]
                # (the prefix before the name: "07  " of "07  Momoiro Da...")
                at = next((i for i in range(len(cut)) if old.startswith(cut[i:])),
                          None)
                if at is None:
                    continue
                full = cut[:at] + new
            else:
                continue
            if font is None:
                font = label_font([new], "", disc.get("font"))
            size = x.get("size", 24)
            x["label"] = _fit(full, pitch - 20, size, squeeze, font)
            changed.append((m["id"], x["id"], x["label"]))
    return changed


def relabel_pictures(data, title_id, k, old, new):
    """A chapter's name changed by hand on the buttons with its picture
    (a chapter menu made ordinary menus): the label that is `old`, however
    its lines are broken, whole or cut short with "...", is `new` fitted
    under the picture as the chapter menu did, on as many lines as the
    menu's labels have (DECISIONS §458). `new` may hold a line break.
    Returns [(menu id, button id, label)] changed."""
    def bare(text):
        return "".join(str(text or "").split())
    was, action = bare(old), f"chapter:{title_id}:{k}"
    rows = [x for x in (" ".join(y.split()) for y in str(new or "").split("\n")) if x][:2]
    if not was or not rows:
        return []
    disc = data.get("disc") or {}
    from .project import STANDARDS, _label_lines
    height = STANDARDS[disc.get("standard", "NTSC")][1]
    a, b = (int(n) for n in disc.get("aspect", "16:9").split(":"))
    changed, grid_ = [], None
    for m in data.get("menus") or []:
        pictures = [x for x in m.get("buttons") or [] if x.get("thumbnail")]
        two = any("\n" in str(y.get("label") or "") for y in pictures)
        for x in pictures:
            label = str(x.get("label") or "")
            has = bare(label)
            if x.get("action") != action or not (
                    has == was or (len(has) > 4 and has.endswith("...") and was.startswith(has[:-3]))):
                continue
            if grid_ is None:
                grid_ = types.SimpleNamespace(width=720, height=height, dar=a / b, label_font=label_font(
                    [" ".join(rows)], "", disc.get("font")))
            # (as wide as it is to the next picture beside it, or its own)
            xs = sorted({y.get("x", LEFT) for y in pictures})
            pitch = min((q - p for p, q in zip(xs, xs[1:])), default=0)
            width = max(pitch - 12, 0) or x["thumbnail"].get("w") or 160
            lines = 2 if two else len(rows)
            x["label"] = _label_lines("\n".join(rows), width, x.get("size", 24), grid_, lines)
            changed.append((m["id"], x["id"], x["label"]))
    return changed


def _kind(c):
    return "digit" if c.isdigit() else "word" if c.isalnum() else None


def _apart(label, i, j):
    """label[i:j] is not part of a longer word or number ("1さくら" holds
    "さくら"; "Bravo!" does not hold "B")."""
    return ((i == 0 or _kind(label[i - 1]) is None or _kind(label[i - 1]) != _kind(label[i]))
            and (j == len(label) or _kind(label[j]) is None
                 or _kind(label[j]) != _kind(label[j - 1])))


# (the buttons a list of names makes; any other is a person's own)
_MADE = re.compile(r"act[0-9]+|playall|prev|next")


def _added(old, new):
    """The buttons and texts a person added to a page of names `old`, put
    on the page `new` made again, their remote keys kept to buttons on it."""
    made_texts = {"text", "x", "y", "size"}
    extra = [dict(b) for b in old.get("buttons") or [] if not _MADE.fullmatch(b.get("id", ""))]
    ids = {b["id"] for b in new["buttons"]} | {b.get("id") for b in extra}
    for b in extra:
        if isinstance(b.get("nav"), dict):
            b["nav"] = {k: v for k, v in b["nav"].items() if v in ids}
    new["buttons"] += extra
    for k, v in old.items():
        if k not in ("id", "buttons", "texts"):
            new[k] = v
    # (the heading: at x 60 and the heading's y, whatever its size; §180;
    # at LEFT and its y since §197, the page's number at the right edge)
    hy = new["texts"][0]["y"] if new.get("texts") else None
    was = round(hy * 40 / 48) if hy is not None else None      # (before 1.6.7)
    made = lambda t: ((t.get("x"), t.get("size")) in ((60, 36), (600, 20), (LEFT, 36))
                      or (t.get("x"), t.get("y")) in ((60, was), (LEFT, hy))
                      or (t.get("size") == 20 and t.get("y") == (hy or 0) + 8))
    keep = [t for t in old.get("texts") or [] if set(t) - made_texts or not made(t)]
    new["texts"] += [dict(t) for t in keep]


def _heading_kept(pages, label, k, key="text"):
    """The heading (`key` "text", or its "size") of the first of the pages
    of an earlier list (`pages`, in order), when a person changed it from
    the disc's label (`label`): kept when the list is written again with no
    heading given (DECISIONS §180). None when there is none to keep. `k`:
    the menu's height / 480; the heading is where a list puts it, or where
    one before 1.6.7 did (§197)."""
    made = {"text", "x", "y", "size"}
    places = ((60, round(40 * k)), (LEFT, round(48 * k)))
    for t in (pages[0].get("texts") or []) if pages else []:
        if isinstance(t, dict) and set(t) <= made and (t.get("x"), t.get("y")) in places:
            v = t.get(key)
            if key == "text":
                # (the label itself, or cut short to fit: as made)
                if not isinstance(v, str) or not v.strip() or v == label or (
                        v.endswith("...") and label.startswith(v[:-3].rstrip())):
                    return None
            return v
    return None


def _route(buttons, turns, columns=2, rows=PER_PAGE // 2):
    """Up, down, left and right of a page, row by row in each column (as
    worked out from where each label's middle is, a wide name pulled the
    remote's down key past the narrow one under the name above it). Under
    the first column is PLAY ALL, under the last NEXT (PREV under the
    middle one of three), with one column all three."""
    by_id = {b["id"]: b for b in buttons}
    acts = [b for b in buttons if b["id"].startswith("act")]
    cols = [acts[c * rows:(c + 1) * rows] for c in range(columns)]
    if not turns:
        foot = [by_id["playall"]] * columns
        under = {0: ["playall"]}
    elif columns == 1:
        foot, under = [by_id["playall"]], {0: ["playall", "prev", "next"]}
    elif columns == 2:
        foot, under = [by_id["playall"], by_id["next"]], {0: ["playall"], 1: ["prev", "next"]}
    else:
        foot = [by_id["playall"], by_id["prev"], by_id["next"]]
        under = {0: ["playall"], 1: ["prev"], 2: ["next"]}
    for c, col in enumerate(cols):
        for r, b in enumerate(col):
            nav = {"up": (col[r - 1] if r else foot[c])["id"],
                   "down": (col[r + 1] if r + 1 < len(col) else foot[c])["id"]}
            if c > 0 and cols[c - 1]:
                nav["left"] = cols[c - 1][min(r, len(cols[c - 1]) - 1)]["id"]
            if c + 1 < columns and cols[c + 1]:
                nav["right"] = cols[c + 1][min(r, len(cols[c + 1]) - 1)]["id"]
            b["nav"] = nav
    for c, names in under.items():
        # (under a column a short last page leaves empty: the player's own way)
        if cols[c]:
            for f in names:
                by_id[f]["nav"] = {"up": cols[c][-1]["id"], "down": cols[c][0]["id"]}


def menu_id_for(data, title_id, pages=1):
    """The menu of names of a title: the one an earlier list of it made
    (by what it plays, renamed or not), else "program", else
    program_<title>, made unique among the project's menus, with room for
    the ids of its `pages`."""
    menus = data.get("menus") or []
    ids = {m.get("id", "") for m in menus}
    for m in menus:
        mid = m.get("id", "")
        base = re.sub(r"-[1-9][0-9]?$", "", mid)
        if names_of(m, title_id):
            first = next((x for x in menus if x.get("id") == base), None)
            return base if first is not None and names_of(first, title_id) \
                and is_page(mid, base, MAX_PAGES) else mid
    # (38 at most: a page id <id>-9 is 40, the most a menu id was; with ten
    # pages or more, 37: <id>-50; DECISIONS §180. Ids may be 100 long now
    # (§310), but a made id stays as it was made before.)
    room = 40 - len(f"-{max(pages, 9)}")
    for n in range(1, 100):
        suffix = f"_{n - 1}" if n > 2 else ""
        cand = "program" if n == 1 else f"program_{title_id}"[:room - len(suffix)] + suffix
        if not any(is_page(i, cand, pages) for i in ids):
            return cand
    raise OncemoreError("no free id for the menu of names")


def effects(before, after, title_id, menu_id):
    """What writing a list of names changes in a project besides the menu of
    names, for the person to read before it is written (DECISIONS §176):
    `before` and `after` are the project JSON without and with apply();
    `menu_id` None: chapters only (no menu of names written, §180).
    Each is a dict with a `code`, its facts, and `message` in English."""
    out = []
    t0 = next((t for t in before.get("titles") or [] if t.get("id") == title_id), {})
    t1 = next((t for t in after.get("titles") or [] if t.get("id") == title_id), {})
    was = [c if isinstance(c, dict) else {"time": c} for c in t0.get("chapters") or []]
    now = [c if isinstance(c, dict) else {"time": c} for c in t1.get("chapters") or []]
    from .project import parse_time

    def secs(c):
        try:
            return round(parse_time(c.get("time")), 3)
        except (TypeError, ValueError):
            return c.get("time")
    changed = [(secs(c), c.get("name")) for c in was] != [(secs(c), c.get("name")) for c in now]
    if len(was) == 1 and secs(was[0]) == 0 and not was[0].get("name"):
        was = []        # (a chapter at the start alone: a title without chapters)
    if was and changed:
        named = sum(1 for c in was if c.get("name"))
        out.append({"code": "chapters_replaced", "count": len(was), "named": named,
                    "message": f"the {len(was)} chapter(s) title {title_id!r} has now"
                    + (f" ({named} with a name)" if named else "")
                    + " are replaced by these; chapters set by hand go "
                    "(a poster frame stays with the chapter it falls in)"})
    own = [m for m in before.get("menus") or [] if not names_of(m, title_id)]
    first = own[0]["id"] if own else None
    if first and not (before.get("disc") or {}).get("first_play") \
            and (after.get("disc") or {}).get("first_play") == f"menu:{menu_id}":
        out.append({"code": "first_play", "menu": menu_id, "was": first,
                    "message": f"the disc will start on menu {menu_id!r}, not on {first!r}; "
                    "to keep it, set the disc's first play"})
    if first and not t0.get("end_action") and t1.get("end_action") == f"menu:{menu_id}":
        out.append({"code": "end_action", "menu": menu_id, "was": first,
                    "message": f"when title {title_id!r} ends, menu {menu_id!r} shows, "
                    f"not {first!r}"})
    if was and changed:
        where = []
        for m in own:
            for b in m.get("buttons") or []:
                if re.search(rf"chapter:{re.escape(title_id)}:\d+", json.dumps(b)):
                    where.append({"menu": m["id"], "button": b.get("id")})
        for pl in before.get("playlists") or []:
            # (an item <title>:<n> or <title>:<n>-<m>: chapters by number)
            if any(re.fullmatch(rf"{re.escape(title_id)}:\d+(-\d+)?", str(x))
                   for x in pl.get("items") or []):
                where.append({"playlist": pl.get("id")})
        if where:
            out.append({"code": "chapter_links", "where": where,
                        "message": f"these play a chapter of title {title_id!r} by its number, "
                        "and the chapter at that number is now another act: "
                        + ", ".join(f"menu {w['menu']!r} button {w['button']!r}" if "menu" in w
                                    else f"playlist {w['playlist']!r}" for w in where)})
    if menu_id is None:
        # (chapters only: a menu of names written before is left as it is,
        # its buttons playing chapters by number, now the new acts; §180)
        kept = [m["id"] for m in before.get("menus") or [] if names_of(m, title_id)]
        if kept and changed:
            out.append({"code": "names_menu_kept", "pages": kept,
                        "message": "the menu of names " + ", ".join(repr(k) for k in kept)
                        + " is left as it is; its buttons play the chapters by number, "
                        "now the new acts"})
        return out
    gone = sorted({m["id"] for m in before.get("menus") or [] if names_of(m, title_id)}
                  - {m["id"] for m in after.get("menus") or []})
    if gone:
        out.append({"code": "pages_removed", "pages": gone, "menu": menu_id,
                    "message": "page(s) " + ", ".join(repr(g) for g in gone)
                    + f" of the earlier list go; links to them go to {menu_id!r}"})
    return out


def _set_chapters(title, result):
    """The title's chapters from `result`, with their names; a poster frame
    chosen by hand stays with the chapter it falls in, when the list is
    written again (DECISIONS §179)."""
    from .project import parse_time
    posters = []
    for c in title.get("chapters") or []:
        if isinstance(c, dict) and c.get("poster") is not None:
            try:
                posters.append((parse_time(c["poster"]), c["poster"]))
            except (TypeError, ValueError):
                pass
    starts, names = list(result["chapters"]), list(result["names"])
    if result.get("head"):
        # (the part before the first play: the title's first chapter, at
        # its start, with no name; the names from chapter 2; §225)
        starts, names = [0.0] + starts, [None] + names
    title["chapters"] = []
    for k, (t, n) in enumerate(zip(starts, names)):
        c = {"time": t, "name": n} if n is not None else {"time": t}
        end = starts[k + 1] if k + 1 < len(starts) else math.inf
        kept = next((raw for at, raw in posters if t <= at < end), None)
        if kept is not None:
            c["poster"] = kept
        title["chapters"].append(c)


def apply(data, title_id, result, menu_id=None, heading=None, options=None, names_menu=True):
    """Write `result` (from plan) into the project JSON `data`: the title's
    chapters with their names, the menus of names (replacing the pages an
    earlier list of this title made, `menu_id` and <menu_id>-n, where they
    were; never a menu of the person's own; new ones after the project's
    own menus, so its first menu stays the disc's root menu), the title
    back to the first page when it ends, and the disc to start on it when
    nothing else is set. Links to a page an earlier, longer list had and
    this one has not go to the first page. `options` (menu_options) set
    the pages' labels and colours, over what an earlier list's pages had.
    With `names_menu` false, the chapters and their names only: no page is
    made or changed, the disc's first play and the title's end action are
    left, and result["menu_id"] is None (DECISIONS §180)."""
    options = menu_options(options)
    from .project import STANDARDS
    # (the part before the first play is a chapter too; §225)
    _check_count(list(result["names"]) + ([None] if result.get("head") else []))
    title = next((t for t in data.get("titles", []) if t.get("id") == title_id), None)
    if title is None:
        raise OncemoreError(f"no title {title_id!r} in the project")
    if not names_menu:
        _set_chapters(title, result)
        result["menu_id"] = None
        return data
    pages = max(1, -(-len(result["names"]) // options.get("per_page", PER_PAGE)))
    menu_id = menu_id or menu_id_for(data, title_id, pages)
    old = data.setdefault("menus", [])

    def ours(x):
        # (every page of an earlier list of this title, a page renamed or
        # left with its old id when the first was renamed, DECISIONS §155)
        return names_of(x, title_id)
    taken = [x["id"] for x in old if is_page(x.get("id", ""), menu_id, pages) and not ours(x)]
    if taken:
        raise OncemoreError(f"menu {taken[0]!r} is the project's own, not a list of names "
                            f"of {title_id!r}", hint="Choose another menu id.")
    disc = data.setdefault("disc", {})
    height = STANDARDS[disc.get("standard", "NTSC")][1]
    heading = heading or options.get("heading") or _heading_kept(
        [x for x in old if ours(x)], heading_of(disc), height / 480) \
        or heading_of(disc)
    if "heading_size" not in options:
        # (a heading's size set before, by an option or by hand, stays)
        size = _heading_kept([x for x in old if ours(x)], None, height / 480, "size")
        if isinstance(size, int) and _NUMBERS["heading_size"][0] <= size \
                <= _NUMBERS["heading_size"][1] and size != MENU_DEFAULTS["heading_size"]:
            options = dict(options, heading_size=size)
    font = label_font(result["names"], heading, disc.get("font"))
    _set_chapters(title, result)
    made = menu(menu_id, title_id, result["names"], heading, height,
                disc.get("aspect", "16:9"), font, options, disc.get("theme"),
                first=2 if result.get("head") else 1)
    before = {x["id"]: x for x in old if ours(x)}
    for m in made:
        if m["id"] in before:
            m.pop("theme_colors", None)          # (the earlier page's record, if any)
            _added(before[m["id"]], m)
            # (a colour asked for now wins over the page's earlier one)
            for k in ("background_color", "highlight_color", "select_color", "text_color"):
                if k in options:
                    m[k] = options[k]
            # (the earlier theme's colours become the theme's now; §204)
            retheme(m, disc.get("theme"), asked=[k for k in _THEMED if k in options])
    at = next((i for i, x in enumerate(old) if ours(x)), len(old))
    gone = {x["id"] for x in old if ours(x)} - {m["id"] for m in made}
    keep = [x for x in old if not ours(x)]
    data["menus"] = keep[:at] + made + keep[at:]
    if gone:
        # (in place: `title` and `disc` stay the project's own; a link
        # inside a script's text as well as a whole one)
        alt = "|".join(re.escape(g) for g in sorted(gone, key=len, reverse=True))
        whole = re.compile(rf"menu:(?:{alt})(?::[A-Za-z0-9_-]+)?")
        inner = re.compile(rf"menu:(?:{alt})(?![A-Za-z0-9_-])(?::[A-Za-z0-9_-]+)?")

        def relink(v):
            if isinstance(v, str):
                return f"menu:{menu_id}" if whole.fullmatch(v) else inner.sub(f"menu:{menu_id}", v)
            if isinstance(v, list):
                v[:] = [relink(x) for x in v]
            elif isinstance(v, dict):
                for k in v:
                    v[k] = relink(v[k])
            return v
        relink(data)
    title.setdefault("end_action", f"menu:{menu_id}")
    disc.setdefault("first_play", f"menu:{menu_id}")
    result["menu_id"] = menu_id
    return data


def chapter_names(title):
    """The names of a title's chapters as a menu of names lists them, and
    whether its first chapter is the part before the first act (no name,
    where another has one). A chapter without a name is "Chapter <n>"."""
    names = [" ".join(str((c.get("name") if isinstance(c, dict) else None) or "").split())
             for c in title.get("chapters") or []]
    head = len(names) > 1 and not names[0] and any(names)
    names = [n or f"Chapter {k + 1}" for k, n in enumerate(names)]
    return names[1:] if head else names, head


def remake(data, title_id, options=None):
    """The title's menu of names made again from its chapters as they are
    now (`apply` with their names): one deleted is gone from it, one added
    or renamed is in it. The chapters themselves are not touched. Returns
    the first page's id (DECISIONS §455)."""
    title = next((t for t in data.get("titles") or [] if t.get("id") == title_id), None)
    if title is None:
        raise OncemoreError(f"no title {title_id!r} in the project")
    if not any(names_of(m, title_id) for m in data.get("menus") or []):
        raise OncemoreError(f"title {title_id!r} has no menu of names")
    names, head = chapter_names(title)
    if not names:
        raise OncemoreError(f"title {title_id!r} has no chapters")
    chapters = title["chapters"]
    result = {"chapters": [0.0] * len(names), "names": names, "head": head}
    apply(data, title_id, result, options=options)
    title["chapters"] = chapters
    return result["menu_id"]
