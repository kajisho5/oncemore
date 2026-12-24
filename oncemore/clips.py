"""Titles made of several clips: their lengths, and the joined preview the
app shows and plays while the title is edited.

On the disc the clips are joined while the title is encoded (encode.py,
clip_graph); nothing is rendered beforehand. The app needs one file to show
frames from and to play, so it gets a preview with the same joins, picture
format and frame rate as the title (MPEG-4 + PCM, cached by everything it
depends on).
"""

import dataclasses
import hashlib
import json
import math
import os
import threading

from . import encode, settings, tools
from .project import clip_starts, retime_thumbs, title_fps

CACHE_VERSION = 1


def resolve(title, disc, probe):
    """Fill in every clip's length from its file, in whole frames of the
    title (so picture and sound meet at the joins). Returns the total."""
    num, den = title_fps(title, disc)
    total = 0.0
    for c in title.clips:
        if c.still:
            length = c.hold
        else:
            dur = probe(c.source).get("duration") or 0.0
            end = min(c.end, dur) if c.end is not None else dur
            length = max(0.0, end - c.start)
        c.duration = math.ceil(length * num / den - 1e-6) * den / num
        total += c.duration
    return total


def apply(project, title, probe):
    """resolve() and, unless the title gives its own, a chapter at every
    clip. Returns the title's length."""
    total = resolve(title, project.disc_for(title), probe)
    if title.clip_chapters:
        starts = []
        for s in clip_starts(title):
            if s < total and (not starts or s > starts[-1]):   # (an empty clip: none)
                starts.append(s)
        title.chapters = starts or [0.0]
        title.chapter_names = [None] * len(title.chapters)
        title.chapter_posters = [None] * len(title.chapters)
    retime_thumbs(project, title, total)
    return total


def apply_all(project, probe):
    """apply() to every title made of clips (the simulator and the flowchart
    need their chapters)."""
    for t in project.titles:
        if t.clips:
            apply(project, t, probe)


def thumbnail_times(project, probe):
    """The thumbnails' times as a build grabs them: clips measured, and the
    last chapter of a recording ending with it (a menu's preview shows the
    disc's pictures; DECISIONS §171)."""
    for t in project.titles:
        if t.clips:
            apply(project, t, probe)
        elif not t.slideshow and t.source and os.path.isfile(t.source):
            try:
                end = probe(t.source).get("duration")
            except Exception:                  # (the build says what is wrong)
                continue
            if end:
                retime_thumbs(project, t, end)


def _sig(path):
    try:
        st = os.stat(path)
        return [path, st.st_size, int(st.st_mtime)]
    except OSError:
        return [path, None, None]


def clip_key(c, sig):
    """What a clip's picture depends on, for cache keys (a join faded through
    black only when it is one, so other keys stay as they were)."""
    return [sig, c.start, c.end] + ([c.hold, c.fit or "fit"] if c.still else []) + (
        [c.transition, c.transition_duration] if c.transition != "cut" else [])


def picture_key(title):
    """A title's own fit and background colour, for cache keys ({} when it
    has neither, DECISIONS §182). A picture clip without a fit of its own
    takes the title's."""
    out = {}
    if getattr(title, "fit", "fit") != "fit":
        out["fit"] = title.fit
        out["own_fits"] = [c.fit for c in title.clips]   # (None: the title's)
    if getattr(title, "background_color", None):
        out["background_color"] = title.background_color
    return out


def preview_path(base_dir, title, disc):
    key = json.dumps({"v": CACHE_VERSION,
                      "clips": [clip_key(c, _sig(c.source)) for c in title.clips],
                      "disc": [disc.standard, disc.aspect, disc.width, disc.height, disc.fps],
                      "mode": getattr(title, "video_mode", None), **picture_key(title)},
                     sort_keys=True, default=str)
    name = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24] + ".mkv"
    return os.path.join(settings.cache_dir(base_dir), "clips", name)


def render_preview(title, disc, out, log, on_progress=None):
    """Join the clips (lengths already resolved) into `out`."""
    tools.require(["ffmpeg", "ffprobe"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    probes = {c.source: encode.probe(c.source) for c in title.clips}
    # the preview is always progressive: frames are what the app shows
    saved = getattr(title, "video_mode", None)
    if saved != "pulldown":
        title.video_mode = "progressive"
    try:
        # (the sound as recorded: its delay, gain and loudness are the
        # build's, so the preview needs no measuring; DECISIONS §200)
        plain = dataclasses.replace(title, audio_delay=0, audio_gain=0.0, loudness=None) \
            if dataclasses.is_dataclass(title) else title
        inputs, graph, _ = encode.clip_graph(plain, probes, disc, plain.video_mode or
                                             "progressive")
    finally:
        title.video_mode = saved
    total = sum(c.duration for c in title.clips)
    # (the rate is said: ffmpeg 7.1 has none after the graph, and MPEG-4 takes
    # no time base of a millionth; DECISIONS §537)
    num, den = title_fps(plain, disc)
    tmp = f"{out}.{os.getpid()}-{threading.get_ident()}.part"   # (one per writer)
    encode.run_ffmpeg(inputs + ["-filter_complex", graph, "-map", "[v]", "-map", "[a0]",
                                "-c:v", "mpeg4", "-q:v", "2", "-r", f"{num}/{den}", "-c:a", "pcm_s16le",
                                "-t", f"{total:.3f}", "-f", "matroska", tmp],
                      total, log, on_progress, what="ffmpeg (clips)")
    os.replace(tmp, out)
    return out


def _rate(info):
    fps = info.get("fps")
    try:
        if isinstance(fps, str) and "/" in fps:
            a, b = fps.split("/")
            fps = int(a) / int(b)
        return round(float(fps), 3) if fps else None
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def join_check(paths, probe):
    """Several recordings joined into one title in the order given (the
    app's *Join files into one title*, DECISIONS §205): the title's clips,
    and what the person should know first. The first recording sets the
    title's picture; a recording of another size or frame rate is converted
    to it (as any clip is), one without sound gets silence, and a file with
    no picture cannot be joined. Returns {"clips", "notes"}; a note is
    {"code", "file", ...} (join_converted, join_silent, join_no_video)."""
    if not isinstance(paths, list) or len(paths) < 2:
        raise ValueError("choose two recordings or more to join")
    notes, first = [], None
    for path in paths:
        info = probe(path)
        if not info.get("has_video"):
            notes.append({"code": "join_no_video", "file": path})
            continue
        size, rate = f"{info.get('width')}x{info.get('height')}", _rate(info)
        if first is None:
            first = (size, rate)
        elif (size, rate) != first:
            notes.append({"code": "join_converted", "file": path, "size": size,
                          "fps": rate, "to_size": first[0], "to_fps": first[1]})
        if not info.get("audio_streams") and not info.get("has_audio"):
            notes.append({"code": "join_silent", "file": path})
    return {"clips": [{"source": p} for p in paths], "notes": notes,
            "ok": not any(n["code"] == "join_no_video" for n in notes)}
