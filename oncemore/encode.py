"""ffmpeg/ffprobe: probing, geometry, bitrate planning and MPEG-2 encoding."""

import contextlib
import dataclasses
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from fractions import Fraction

from . import settings, tools
from .errors import OncemoreError, ProjectError, ToolFailedError
from . import captions, pulldown
from .chapterfile import clock
from .project import FILM_FPS, button_times, chapter_points, gop_limits, title_fps

# Upper limits we allow ourselves (DVD-Video allows 9.8 Mbit/s video and
# 10.08 Mbit/s total; staying below leaves headroom for players).
MAX_VIDEO_BPS = 8_000_000
MAX_TOTAL_BPS = 9_800_000
MAX_VIDEO_PEAK_BPS = 9_000_000
MIN_VIDEO_BPS = 1_000_000
LOW_QUALITY_BPS = 3_000_000
# below this a long show's picture breaks into blocks in fast movement on a
# television (DECISIONS §196): said when the titles share the disc's rate
WATCHABLE_BPS = 4_500_000

MUX_OVERHEAD = 0.03          # MPEG program-stream / NAV pack overhead
DISC_SAFETY = 0.02           # keep 2 % of the disc free
IFO_RESERVE = 4 * 1024 * 1024
MENU_VIDEO_BPS = 4_000_000   # still menus; real size is usually far smaller
MOTION_MENU_VIDEO_BPS = 6_000_000
MENU_AUDIO_BPS = 192_000


# --------------------------------------------------------------------------
# probing
# --------------------------------------------------------------------------

# elementary video streams (.m2v and the like): their average rate is the
# demuxer's default (25), the stream's own rate is r_frame_rate
RAW_VIDEO = {"mpegvideo", "mpeg1video", "h264", "hevc", "m4v"}


def probe(path):
    """Return a dict describing the first video/audio stream of `path`."""
    tools.require(["ffprobe"])
    cmd = [tools.find("ffprobe"), "-v", "error", "-print_format", "json",
           "-show_format", "-show_streams", "-show_chapters", path]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        raise ToolFailedError(f"ffprobe timed out on {path}")
    if p.returncode != 0:
        raise ToolFailedError(f"ffprobe cannot read {path}", details={"output": tools.tail(p.stderr)},
                              code="cannot_read", params={"file": os.path.basename(path)})
    info = json.loads(p.stdout or "{}")
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = info.get("format", {})
    out = {"path": path, "has_video": v is not None, "has_audio": a is not None,
           "audio_streams": sum(1 for s in streams if s.get("codec_type") == "audio"),
           "audio": [{"codec": s.get("codec_name"), "rate": int(s.get("sample_rate", 0) or 0),
                      "channels": int(s.get("channels", 0) or 0),
                      "bit_rate": int(s.get("bit_rate", 0) or 0),
                      "profile": s.get("profile"),
                      # (its bits per sample: 24 for 24-bit PCM or FLAC, 0
                      # for a lossy codec, which decodes to float; §216)
                      "sample_fmt": s.get("sample_fmt"),
                      "bits": int(s.get("bits_per_raw_sample", 0) or 0)
                      or int(s.get("bits_per_sample", 0) or 0),
                      # (the language the file says it is in: jpn, eng; §512)
                      "lang": (s.get("tags") or {}).get("language")}
                     for s in streams if s.get("codec_type") == "audio"],
           "duration": _float(fmt.get("duration")) or (_float(v.get("duration")) if v else None),
           "bit_rate": int(fmt.get("bit_rate", 0) or 0),
           "format": fmt.get("format_name"),
           # chapter markers in the file (MP4, MOV, MKV ...): start and title
           "chapters": _chapters(info)}
    if v:
        sar = _ratio(v.get("sample_aspect_ratio")) or Fraction(1)
        out.update({
            "width": int(v["width"]), "height": int(v["height"]), "sar": sar,
            "fps": (_ratio(v.get("r_frame_rate")) if fmt.get("format_name") in RAW_VIDEO else None)
                   or _ratio(v.get("avg_frame_rate")) or _ratio(v.get("r_frame_rate")),
            "codec": v.get("codec_name"),
            "pix_fmt": v.get("pix_fmt"),
            "video_bit_rate": int(v.get("bit_rate", 0) or 0),
            "profile": v.get("profile"), "level": int(v.get("level", 0) or 0),
            "interlaced": v.get("field_order") in ("tt", "bb", "tb", "bt"),
            "field_order": v.get("field_order"),
        })
        # a phone's HDR recording (PQ or HLG, BT.2020): tone-mapped to SDR
        # when it is fitted (fit_filter; DECISIONS §200). None: SDR
        out["hdr"] = _hdr(path, v)
        if out["hdr"] and v.get("color_range") == "pc":
            out["hdr_full"] = True
        turn = _rotation(v)
        if turn:
            # a recording with rotation metadata (a phone held upright):
            # ffmpeg turns it when it decodes, so the picture every filter
            # gets, and the one fitted to the frame, is the one shown, not
            # the one stored (it was stretched to the frame; DECISIONS §193)
            out["rotation"] = turn
            if turn in (90, 270):
                out.update(width=out["height"], height=out["width"], sar=1 / sar)
    if a:
        out.update({"audio_codec": a.get("codec_name"),
                    "audio_rate": int(a.get("sample_rate", 0) or 0),
                    "audio_channels": int(a.get("channels", 0) or 0)})
    if out["duration"] is None and (v or a):
        out["duration"] = _stream_length(path, "v:0" if v else "a:0")
    return out


# the transfer characteristics (ffprobe's color_transfer) of HDR video
HDR_TRANSFERS = {"smpte2084": "pq", "arib-std-b67": "hlg"}
# HDR10's static metadata (side_data_type), which only a PQ picture carries
HDR_SIDE_DATA = {"Mastering display metadata", "Content light level metadata"}


def _hdr(path, stream):
    """"pq" or "hlg" when a video stream is HDR, else None.

    The stream's color_transfer says so in ffprobe 6 to 9. When the stream
    gives none (an untagged container, or an ffprobe that leaves the field
    out) but the picture could be HDR (10 or 12 bits, or BT.2020 primaries),
    the first frame's own tag is read, and then HDR10's mastering display
    metadata, which only PQ carries. A known SDR transfer is taken as it is."""
    trc = stream.get("color_transfer")
    if trc in HDR_TRANSFERS:
        return HDR_TRANSFERS[trc]
    if trc not in (None, "", "unknown", "reserved"):
        return None
    deep = any(b in (stream.get("pix_fmt") or "") for b in ("p10", "p12"))
    if not (deep or stream.get("color_primaries") == "bt2020"):
        return None
    side = {sd.get("side_data_type") for sd in stream.get("side_data_list") or []}
    cmd = [tools.find("ffprobe"), "-v", "error", "-select_streams", f"{stream.get('index', 0)}",
           "-read_intervals", "%+#1", "-show_entries",
           "frame=color_transfer:frame_side_data=side_data_type", "-of", "json", path]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        frames = json.loads(p.stdout or "{}").get("frames") or []
    except (subprocess.TimeoutExpired, ValueError):
        frames = []
    for f in frames[:1]:
        if f.get("color_transfer") in HDR_TRANSFERS:
            return HDR_TRANSFERS[f["color_transfer"]]
        side |= {sd.get("side_data_type") for sd in f.get("side_data_list") or []}
    return "pq" if side & HDR_SIDE_DATA else None


def _rotation(stream):
    """How far a video stream's rotation metadata turns its picture when it
    is shown: 90, 180 or 270 degrees clockwise, else 0 (ffprobe's display
    matrix side data, `rotation`, counter-clockwise; the older `rotate` tag,
    clockwise). Only the quarter turns ffmpeg makes by itself on decoding."""
    turn = None
    for sd in stream.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                turn = -float(sd["rotation"])
            except (TypeError, ValueError):
                pass
    if turn is None:
        try:
            turn = float((stream.get("tags") or {}).get("rotate"))
        except (TypeError, ValueError):
            return 0
    turn %= 360
    return next((q for q in (90, 180, 270) if abs(turn - q) < 1), 0)


def _stream_length(path, stream):
    """Length of a stream whose file gives none (an elementary stream such as
    .m2v): the end of its last packet."""
    cmd = [tools.find("ffprobe"), "-v", "error", "-select_streams", stream, "-show_entries",
           "packet=pts_time,dts_time,duration_time", "-of", "csv=p=0", path]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return None
    end = None
    for line in p.stdout.splitlines():
        f = [_float(x) or 0.0 for x in line.split(",")[:3]]
        if len(f) == 3:
            e = max(f[0], f[1]) + f[2]
            end = e if end is None or e > end else end
    return end or None


# -- what was encoded, against what was asked (DECISIONS §489) --

END_SLACK = 0.5          # seconds a title's picture may end early (a few pictures; a rounded time)
MP4_BOXES = (b"ftyp", b"moov", b"mdat", b"moof", b"wide", b"free", b"skip", b"pnot", b"uuid")


def cut_off(path):
    """How many bytes the file `path` lacks by its own account: a copy or a
    download that stopped (0: none, or it does not say). An MP4's or MOV's
    boxes, or a Matroska file's segment, then go past its end."""
    def number(b):
        return int.from_bytes(b, "big")
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(64)
            if head[4:8] in MP4_BOXES:
                at, kind = 0, b""
                while at + 8 <= size:
                    f.seek(at)
                    box = f.read(16)
                    n, kind = number(box[:4]), box[4:8]
                    if n == 1 and len(box) == 16:
                        n = number(box[8:])
                    if n < 8:                   # (0: up to the end of the file)
                        return 0
                    at += n
                # (some cameras add data of their own at the end, which is no box)
                return max(0, at - size) if kind in MP4_BOXES else 0
            if head[:4] == b"\x1a\x45\xdf\xa3":
                def length(at):
                    """(an EBML length at `at`, where it ends); None: unknown."""
                    width = 9 - head[at].bit_length()
                    value = number(head[at:at + width]) & ((1 << 7 * width) - 1)
                    return None if value == (1 << 7 * width) - 1 else value, at + width
                n, at = length(4)
                at += n
                if head[at:at + 4] == b"\x18\x53\x80\x67":
                    n, at = length(at + 4)
                    return 0 if n is None else max(0, at + n - size)
    except (OSError, IndexError, TypeError):
        pass
    return 0


def picture_length(path):
    """Seconds from the first picture of an encoded title (a program or
    transport stream) to the end of its last: ffprobe reads the end of such a
    file for it. None when it gives none."""
    p = subprocess.run([tools.find("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=duration", "-of", "csv=p=0", path], capture_output=True, text=True)
    # (a transport stream's streams are listed again under its program: the first line)
    return _float((p.stdout.split() or [""])[0].strip(","))


def _last_picture(path, start, end):
    """When the last picture of `path` between `start` and `end` (seconds
    from the start of the file) begins, or None: its packets, from a little
    before `end`, then from further back."""
    def ask(*args):
        p = subprocess.run([tools.find("ffprobe"), "-v", "error", *args, "-of", "csv=p=0", path],
                           capture_output=True, text=True)
        return [_float(x.split(",")[0]) for x in p.stdout.split()]
    # (the file's own clock may start anywhere)
    first = (ask("-show_entries", "format=start_time") or [None])[0] or 0.0
    back = 10.0
    while True:
        at = max(start, end - back)
        times = [x - first for x in
                 ask("-select_streams", "v:0", "-read_intervals", f"{first + at:.3f}%{first + end:.3f}",
                     "-show_entries", "packet=pts_time") if x is not None and start <= x - first < end]
        if times or at <= start:
            return max(times, default=None)
        back *= 4


def check_end(title, info, out_path):
    """Stop when the encoded title `out_path` ends before the title does and
    its files have more: the end would be missing on the disc. (A file whose
    sound goes on after its picture is no such case.)"""
    want, got = info["duration"], picture_length(out_path)
    if got is None or want - got <= END_SLACK:
        return
    parts = [(c.source, c.start, c.duration) for c in title.clips if not c.still] \
        if title.clips else [] if "still" in info else [(title.source, 0.0, want)]
    where = {"title": title.name or title.id, "at": clock(got, 1), "end": clock(want, 1)}
    for path, _, _ in parts:
        if cut_off(path):
            raise OncemoreError(
                f"title {title.id!r}: {os.path.basename(path)} is cut off (a copy or a download that "
                f"stopped), so its picture ends at {where['at']} and not at {where['end']}",
                hint="Copy the file again, or set where the title ends before the missing part.",
                code="source_cut_off", params={**where, "file": os.path.basename(path)})
    missing = 0.0
    for path, start, length in parts:
        last = _last_picture(path, start, start + length)
        missing += length - (last - start if last is not None else 0.0)
    if want - got - missing > END_SLACK:
        raise OncemoreError(
            f"title {title.id!r}: its picture was encoded up to {where['at']} and its file goes on to "
            f"{where['end']}, so the end would be missing on the disc",
            hint="Build it again. When it stops at the same place, the file cannot be read there: play "
                 "that place, and export the file again.", code="title_cut_short", params=where)


def _chapters(info):
    out = []
    for c in info.get("chapters", []):
        try:
            t = float(c.get("start_time"))
        except (TypeError, ValueError):
            continue
        if t >= 0:
            out.append({"time": round(t, 6), "name": (c.get("tags") or {}).get("title", "")})
    return sorted(out, key=lambda c: c["time"])


def _float(s):
    try:
        f = float(s)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def _ratio(s):
    if not s or s in ("N/A", "0:1", "0/0", "0/1"):
        return None
    sep = ":" if ":" in s else "/"
    a, b = s.split(sep)
    try:
        if int(b) == 0 or int(a) == 0:
            return None
        return Fraction(int(a), int(b))
    except ValueError:
        return None


# --------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------

def _even(v):
    return max(2, int(round(v / 2.0)) * 2)


def fit_geometry(src_w, src_h, src_sar, width, height, dar):
    """Scale size and pad offset to fit a source into a DVD frame.

    The DVD frame is `width` x `height` storage pixels displayed at `dar`.
    Wider sources get letterboxed, narrower ones pillarboxed.
    Returns (scaled_w, scaled_h, pad_x, pad_y).
    """
    src_dar = src_w * float(src_sar) / src_h
    if abs(src_dar - dar) < 0.01:
        w, h = width, height
    elif src_dar > dar:
        w, h = width, _even(height * dar / src_dar)
    else:
        w, h = _even(width * src_dar / dar), height
    w, h = min(w, width), min(h, height)
    return w, h, ((width - w) // 4) * 2, ((height - h) // 4) * 2


def video_mode(title, info, disc):
    """How a title's picture is stored: "progressive", "interlaced" or
    "pulldown" (23.976 fps film flagged for 3:2 pulldown), from the title's
    `scan` setting and its source (see DECISIONS §32)."""
    want = getattr(title, "scan", "auto") or "auto"
    if want == "ivtc":
        return "pulldown"              # film recovered from telecined video (fit_filter)
    if want != "auto":
        return want
    num, den = disc.fps
    rate, src = num / den, float(info.get("fps") or 0)
    if info.get("interlaced"):
        # (some files report the field rate instead of the frame rate)
        same = abs(src - rate) < 0.05 or abs(src - 2 * rate) < 0.1
        return "interlaced" if same else "progressive"
    if disc.standard == "NTSC" and abs(src - FILM_FPS[0] / FILM_FPS[1]) < 0.01:
        return "pulldown"
    if abs(src - 2 * rate) < 0.1:
        return "interlaced"            # 59.94p / 50p: keep the motion as fields
    return "progressive"


def is_ivtc(title):
    return getattr(title, "scan", None) == "ivtc"


def fill_crop(info, dar):
    """(crop filter + ",", info of the cropped picture) cutting a picture's
    edges so that it has the display aspect `dar` (for fill)."""
    w, h = info["width"], info["height"]
    sar = float(info.get("sar", 1) or 1)
    if w * sar / h > dar:
        cw, ch = min(w, int(round(h * dar / sar / 2)) * 2), h
    else:
        cw, ch = w, min(h, int(round(w * sar / dar / 2)) * 2)
    return f"crop={cw}:{ch}," if (cw, ch) != (w, h) else "", dict(info, width=cw, height=ch)


def pad_color(color):
    """fit_filter's pad colour for a title's background_color (#RRGGBB;
    None: black, as before DECISIONS §182)."""
    return f"0x{color[1:7]}" if color else "black"


def title_fit(title):
    """fit_filter's fill, pad_color and tone_map for a title's own `fit`,
    `background_color` (DECISIONS §182) and `tone_map` (§200)."""
    return {"fill": getattr(title, "fit", "fit") == "fill",
            "pad_color": pad_color(getattr(title, "background_color", None)),
            "tone_map": getattr(title, "tone_map", True)}


def tone_map_filter(info):
    """The filters that bring an HDR picture (info["hdr"]: "pq" or "hlg",
    BT.2020) to SDR BT.709, first in fit_filter's chain (DECISIONS §200).
    With zscale (ffmpeg built with zimg): to linear light, the Hable curve
    (tonemap), and back to BT.709. Without it no tone mapping is possible
    here: only the BT.2020 matrix and primaries are read correctly (scale's
    in_color_matrix), so the colours are right but the picture stays flat;
    build.inspect warns of that."""
    rng = "pc" if info.get("hdr_full") else "tv"
    if tools.has_filter("zscale"):
        # (the frames are tagged as the probe read them: zscale fails on a
        # frame whose tags say nothing, whatever it is told it is)
        tin = "smpte2084" if info["hdr"] == "pq" else "arib-std-b67"
        return (f"setparams=color_primaries=bt2020:color_trc={tin}:colorspace=bt2020nc,"
                f"zscale=tin={tin}:pin=bt2020:min=bt2020nc:rin={rng}:t=linear:npl=100,"
                "format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
                "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
    return f"scale=in_color_matrix=bt2020:out_color_matrix=bt709:in_range={rng}:out_range=tv," \
           "format=yuv420p"


def fit_filter(info, disc, pad_color="black", fps=True, mode="progressive", ivtc=False,
               fill=False, tone_map=True):
    """ffmpeg -vf chain that converts `info` (from probe) to the disc format.

    mode "interlaced" works on fields: the source is split into one picture
    per field (bwdif send_field) or taken at the field rate, scaled, and
    woven back into top-field-first frames. mode "pulldown" keeps 23.976
    film frames (the pulldown flags are set after encoding). mode "fields":
    progressive, one picture per field of an interlaced source (720p at
    50 / 59.94, which keeps the fields' motion). ivtc: the
    source is film that was telecined to 29.97i; its film frames are put
    back together (field matching, then the duplicate in every five frames
    dropped) instead of being deinterlaced. fill: a picture of another shape
    fills the frame, its edges cropped (fill_crop, after the deinterlacing)
    instead of being fitted with bars of `pad_color` around it. tone_map:
    an HDR picture (info["hdr"]) is tone-mapped to SDR first
    (tone_map_filter); else it is converted as any other (washed out)."""
    crop = ""
    if fill:
        crop, info = fill_crop(info, disc.dar)
    w, h, px, py = fit_geometry(info["width"], info["height"], info.get("sar", 1),
                                disc.width, disc.height, disc.dar)
    num, den = disc.fps
    parts = [tone_map_filter(info)] if tone_map and info.get("hdr") else []
    if mode == "interlaced":
        if info.get("interlaced"):
            parts.append("bwdif=mode=send_field")
        parts.append(f"fps={2 * num}/{den}")
    elif ivtc:
        parts += ["fieldmatch=order=auto:combmatch=full", "yadif=deint=interlaced", "decimate"]
        if fps:
            parts.append(f"fps={FILM_FPS[0]}/{FILM_FPS[1]}")
    else:
        if info.get("interlaced"):
            parts.append("bwdif=mode=send_field" if mode == "fields" else "bwdif")
        if fps:
            n, d = FILM_FPS if mode == "pulldown" else (num, den)
            parts.append(f"fps={n}/{d}")
    if crop:
        parts.append(crop.rstrip(","))
    parts.append(f"scale={w}:{h}:flags=bicubic:out_color_matrix={getattr(disc, 'matrix', 'bt601')}:out_range=tv")
    if (w, h) != (disc.width, disc.height):
        parts.append(f"pad={disc.width}:{disc.height}:{px}:{py}:color={pad_color}")
    if mode == "interlaced":
        # a vertical low-pass against twitter only when the picture was resized
        lowpass = "complex" if (info["width"], info["height"]) != (w, h) else "off"
        parts.append(f"interlace=scan=tff:lowpass={lowpass},setfield=tff")
    a, b = disc.aspect.split(":")
    parts.append(f"setdar={a}/{b}")
    return ",".join(parts)


# --------------------------------------------------------------------------
# bitrate planning
# --------------------------------------------------------------------------

def plan_bitrate(items, capacity, menu_seconds=0.0, fixed=None, motion_seconds=0.0,
                 other_bytes=0, bigger=None):
    """Choose the average video bitrate.

    items: list of (duration_seconds, audio_bps) or (duration_seconds,
    audio_bps, title_bps[, copied]) for every title; title_bps fixes that
    title's video bitrate and the others share what is left. With `copied`
    the picture is used as it is, so title_bps is its own rate and is not held
    to the encoder's cap. motion_seconds: the part of menu_seconds made of
    motion menus and transitions (encoded at a higher rate); other_bytes:
    files put on the disc beside the video (disc.rom_files); bigger: the
    larger disc to suggest when the content does not fit (None: none). Returns a dict with
    "video_bps" (the shared rate), "per_title" (the rate of each item),
    "estimated_bytes", "capacity" and "warnings". Raises ProjectError if the
    content cannot fit.
    """
    items = [tuple(it) + (None,) * (4 - len(it)) for it in items]
    total = sum(d for d, _, _, _ in items)
    if total <= 0:
        raise ProjectError("titles have zero total duration")
    max_audio = max(a for _, a, _, _ in items)
    cap = min(MAX_VIDEO_BPS, MAX_TOTAL_BPS - max_audio)

    def own(f, copied):
        return f if copied else min(f, cap)

    motion_seconds = min(motion_seconds, menu_seconds)
    menu_bytes = ((menu_seconds - motion_seconds) * MENU_VIDEO_BPS +
                  motion_seconds * MOTION_MENU_VIDEO_BPS +
                  menu_seconds * MENU_AUDIO_BPS) / 8 * (1 + MUX_OVERHEAD)
    usable = capacity * (1 - DISC_SAFETY) - IFO_RESERVE - menu_bytes - other_bytes
    audio_bits = sum(d * a for d, a, _, _ in items)
    own_bits = sum(d * own(f, c) for d, _, f, c in items if f)
    shared = sum(d for d, _, f, _ in items if not f)
    left = usable * 8 / (1 + MUX_OVERHEAD) - audio_bits - own_bits
    fit = left / shared if shared else float("inf")
    use = f"Use {bigger}, shorter titles" if bigger else "Use shorter titles"
    warnings = []
    if fixed:
        video = min(int(fixed), cap)
        if video < fixed:
            warnings.append(f"video bitrate limited to {video // 1000}k by the DVD rate limit")
    else:
        video = int(min(cap, fit)) if shared else cap
    per_title = [int(own(f, c)) if f else video for _, _, f, c in items]
    est = (sum(d * (v + a) for (d, a, _, _), v in zip(items, per_title)) / 8) \
        * (1 + MUX_OVERHEAD) + menu_bytes + IFO_RESERVE + other_bytes
    if not fixed and shared and left <= 0:
        raise ProjectError(
            "content does not fit: the sound, the menus and the titles with their own video "
            "bitrate (or their picture used as it is) already take the whole disc. "
            f"{use} or AC-3 instead of LPCM.", code="not_fit_full")
    if not fixed and fit < MIN_VIDEO_BPS:
        raise ProjectError(
            f"content does not fit: {shared / 60:.1f} min would need a video bitrate of "
            f"{max(fit, 0) / 1e6:.2f} Mbit/s (minimum {MIN_VIDEO_BPS / 1e6:.1f}). "
            f"{use} or AC-3 instead of LPCM.", code="not_fit",
            params={"minutes": f"{shared / 60:.1f}", "rate": f"{max(fit, 0) / 1e6:.2f}",
                    "min": f"{MIN_VIDEO_BPS / 1e6:.1f}"})
    if (fixed or not shared) and est > capacity:
        how = "the fixed video bitrate" if fixed else \
            "every title's own video bitrate (or its picture used as it is)"
        raise ProjectError(f"estimated size {est / 2**30:.2f} GiB exceeds the "
                           f"{capacity / 2**30:.2f} GiB disc with {how}", code="estimate_too_big",
                           params={"gib": f"{est / 2**30:.2f}", "max": f"{capacity / 2**30:.2f}"})
    codes = {}
    if video < LOW_QUALITY_BPS:
        warnings.append(f"average video bitrate is only {video / 1e6:.2f} Mbit/s; "
                        "expect visible compression artefacts")
    elif not fixed and shared and video < WATCHABLE_BPS:
        rate = f"{video / 1e6:.2f}"
        fix = f"use a {bigger} disc or split the show over two discs" if bigger else \
            "split the show over two discs"
        w = (f"the picture gets {rate} Mbit/s on average ({total / 3600:.1f} hours of video "
             f"on one disc). Below about {WATCHABLE_BPS / 1e6:.1f} Mbit/s, fast movement can "
             f"look blocky on a TV. For a clearer picture, {fix}.")
        warnings.append(w)
        codes[w] = {"code": "low_rate_bigger" if bigger else "low_rate",
                    "params": {"rate": rate, "hours": f"{total / 3600:.1f}",
                               "min": f"{WATCHABLE_BPS / 1e6:.1f}", "bigger": bigger or ""}}
    # the bit budget: what each title takes (its streams and their packets),
    # the menus, and the disc's own files
    titles = [int(d * (v + a) / 8 * (1 + MUX_OVERHEAD))
              for (d, a, _, _), v in zip(items, per_title)]
    budget = {"titles": titles, "menus": int(menu_bytes), "other": IFO_RESERVE + int(other_bytes)}
    return {"video_bps": video, "per_title": per_title, "estimated_bytes": int(est),
            "capacity": capacity, "total_seconds": total, "warnings": warnings,
            "warning_codes": codes, "budget": budget}


def peak_bitrate(audio_bps):
    return min(MAX_VIDEO_PEAK_BPS, MAX_TOTAL_BPS - audio_bps)


# --------------------------------------------------------------------------
# running ffmpeg with progress
# --------------------------------------------------------------------------

# ffmpeg reports progress about twice a second; this long without a single
# report means it is stuck (it is then stopped and the log tail reported).
STALL_SECONDS = 300


@contextlib.contextmanager
def _through(path, func):
    """A path for ffmpeg to write to whose bytes go through func(reader,
    writer) into the file `path` as they come (a named pipe read by a
    thread), so the whole of ffmpeg's output is never on disk. Where there
    are no named pipes, the output is written whole first, then passed
    through."""
    tmp = tempfile.mkdtemp(prefix="oncemore-pipe-")
    fifo = os.path.join(tmp, os.path.basename(path))
    try:
        os.mkfifo(fifo)
    except (AttributeError, OSError):
        shutil.rmtree(tmp, ignore_errors=True)
        part = path + ".part"
        yield part
        with open(part, "rb") as src, open(path, "wb") as dst:
            func(src, dst)
        os.remove(part)
        return
    # (our own writer is held until ffmpeg is done: the reader opens at once,
    # and sees the end only then, even when ffmpeg never opened the pipe)
    rfd = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
    wfd = os.open(fifo, os.O_WRONLY)
    os.set_blocking(rfd, True)
    errors = []

    def pump():
        try:
            with os.fdopen(rfd, "rb") as src, open(path, "wb") as dst:
                func(src, dst)
        except BaseException as e:            # (ffmpeg then fails on the closed pipe)
            errors.append(e)
    thread = threading.Thread(target=pump, daemon=True)
    thread.start()
    failed = None
    try:
        yield fifo
    except Exception as e:
        failed = e
    finally:
        os.close(wfd)
        thread.join()
        shutil.rmtree(tmp, ignore_errors=True)
    if errors:
        raise errors[0]
    if failed:
        raise failed


def thread_args(args, threads):
    """ffmpeg's arguments with at most `threads` threads for each decoder,
    the filters and the encoders (Preferences > Encoder threads, §236): -threads
    before every input and before the output (its last argument), and the
    filters' own limits. 0 or None: as they are (ffmpeg chooses)."""
    if not threads:
        return args
    n = str(int(threads))
    out = ["-filter_threads", n, "-filter_complex_threads", n]
    for a in args[:-1]:
        if a == "-i":
            out += ["-threads", n]
        out.append(a)
    return out + ["-threads", n, args[-1]]


def run_ffmpeg(args, duration, log, on_progress=None, cwd=None, what="ffmpeg", through=None):
    """Run ffmpeg with -progress and report fraction via on_progress(f).
    through: a function (reader, writer) that ffmpeg's output (the last
    argument) passes through on its way to its file (see _through)."""
    if through:
        out = args[-1] if os.path.isabs(args[-1]) or not cwd else os.path.join(cwd, args[-1])
        with _through(out, through) as pipe:
            run_ffmpeg(list(args[:-1]) + [pipe], duration, log, on_progress, cwd, what)
        return
    cmd = [tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1",
           "-nostats"] + thread_args(list(args), settings.encoder_threads())
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, "w", encoding="utf-8", errors="replace") as lf:
        lf.write("$ " + " ".join(tools._q(c) for c in cmd) + "\n")
        lf.flush()
        try:
            proc = tools.popen(cmd, stdout=subprocess.PIPE, stderr=lf, cwd=cwd, text=True,
                               stdin=subprocess.DEVNULL)
        except FileNotFoundError as e:
            raise tools.MissingToolsError(f"Cannot execute ffmpeg: {e}", hint=tools.install_hint())
        # (the job's clock: a paused job's ffmpeg is not stalled; §236)
        clock = tools._clock()
        last = [clock()]
        stalled = threading.Event()

        def watchdog():
            while proc.poll() is None:
                if clock() - last[0] > STALL_SECONDS:
                    stalled.set()
                    proc.kill()
                    return
                time.sleep(1)
        threading.Thread(target=watchdog, daemon=True).start()
        try:
            for line in proc.stdout:
                last[0] = clock()
                key, _, val = line.strip().partition("=")
                if key in ("out_time_us", "out_time_ms") and on_progress and duration:
                    try:
                        t = int(val) / 1e6
                    except ValueError:
                        continue
                    on_progress(min(1.0, t / duration))
            proc.stdout.close()
            rc = proc.wait()
        except BaseException:
            # (stopped: the job's Cancel, Ctrl-C; ffmpeg must not go on writing)
            tools._kill(proc)
            raise
        tools.finished(proc)
    if rc != 0:
        with open(log, encoding="utf-8", errors="replace") as lf:
            out = lf.read()
        if stalled.is_set():
            raise ToolFailedError(f"{what} made no progress for {STALL_SECONDS} s",
                                  details={"log": log, "output": tools.tail(out)})
        raise tools.failed(what, f"failed (exit {rc})", out, {"log": log})
    if on_progress:
        on_progress(1.0)


# --------------------------------------------------------------------------
# titles
# --------------------------------------------------------------------------

def _color_args(disc):
    if disc.standard == "PAL":
        return ["-color_primaries", "bt470bg", "-color_trc", "gamma28", "-colorspace", "bt470bg"]
    return ["-color_primaries", "smpte170m", "-color_trc", "smpte170m", "-colorspace", "smpte170m"]


# 16-bit LPCM is encoded in 80-sample frames (one DVD LPCM frame, 1/600 s) so that
# ffmpeg's packet PTS line up with frame starts; see lpcmfix.py.
# Resampling/remixing must happen before the split: a converter ffmpeg inserts
# after the user filters would re-chunk the frames.
LPCM_FRAME_FILTER = ("aresample=48000,aformat=sample_fmts=s16:channel_layouts=stereo,"
                     "asetnsamples=n=80:p=0")

# LPCM's bit depth and dither (DECISIONS §216, §222). audio.lpcm_bits:
# "auto" keeps a 20- or 24-bit source at 24 bits on both discs (pcm_bluray
# and pcm_dvd write 16 or 24 bits; vtskit 0.6.0 takes a DVD stream's depth
# from its packets into the IFO), else 16. audio.dither: how the sound is
# brought to fewer bits (ffmpeg's aresample dither_method); only when it is
# (lpcm_reduces), triangular unless set, "none" to round as 1.6.11 did.
# (LPCM_BITS and DITHERS, the values the keys take, are project.py's)
DEFAULT_DITHER = "triangular"


def stream_bits(a):
    """Bits per sample a probed sound stream (encode.probe's "audio") brings
    to the encoder: its own (16, 24 ...), or 32 for sound decoded to float
    or 32-bit integers with no depth of its own (AAC, MP3, AC-3)."""
    if a.get("bits"):
        return a["bits"]
    fmt = a.get("sample_fmt") or ""
    return 32 if fmt.startswith(("flt", "dbl", "s32", "s64")) else 16


def title_streams(title, probe):
    """The probed sound streams an encoded title takes its sound from."""
    if title.clips:
        pairs = [(c.source, 0) for c in title.clips if not c.still]
    else:
        pairs = [(tr.source, tr.stream) for tr in title.audio_tracks]
    out = []
    for src, k in pairs:
        streams = probe(src).get("audio") or []
        if k < len(streams):
            out.append(streams[k])
    return out


def lpcm_reduces(title, streams, bits):
    """Whether the samples that reach the encoder have more than `bits`
    bits: a deeper source, or sound oncemore changes (another rate, other
    channels, a level, a fade between clips). Only then is there anything
    to dither; a 16-bit stereo 48 kHz source left as it is stays exact."""
    changed = bool(getattr(title, "audio_gain", 0)) or \
        getattr(title, "loudness", None) is not None or \
        any(getattr(c, "transition", "cut") == "fade" for c in title.clips[:-1])
    return changed or any(stream_bits(a) > bits or a.get("rate") != 48000
                          or (a.get("channels") or 2) > 2 for a in streams)


def lpcm_plan(title, streams, bd):
    """(bits, dither or None, deep) of an LPCM title: the bits written, the
    dither_method that brings the sound to them, and whether a source is
    deeper than 16 bits (20- or 24-bit PCM, FLAC ...)."""
    deep = any(a.get("bits", 0) > 16 for a in streams)
    want = getattr(title, "lpcm_bits", "auto")
    bits = 24 if want == 24 or want == "auto" and deep else 16
    return (bits,) + lpcm_dither(title, streams, bits) + (deep,)


def lpcm_dither(title, streams, bits):
    """(dither_method, "none" or None,) for sound written at `bits`: None
    when nothing is reduced."""
    method = getattr(title, "dither", None) or DEFAULT_DITHER
    if not lpcm_reduces(title, streams, bits):
        return (None,)
    return (method,)


def lpcm_filter(title, bd=False):
    """The end of an LPCM title's sound chain: 48 kHz stereo at the title's
    bits (title.lpcm_depth, from lpcm_plan), dithered there when
    title.lpcm_dither says so, and on a DVD at 16 bits cut into 80-sample
    frames. A 16-bit title without dither has 1.6.11's (LPCM_FRAME_FILTER;
    nothing on a Blu-ray, whose encoder converts). At 24 bits pcm_dvd makes
    168-sample packets whatever comes in, so a DVD gets no framing there;
    lpcmfix puts each PES's PTS on its first 1/600 s frame (§222)."""
    bits, dither = getattr(title, "lpcm_depth", 16), getattr(title, "lpcm_dither", None)
    if bits == 16 and not dither:
        return "" if bd else LPCM_FRAME_FILTER
    # (in float first, so that the conversion to fewer bits is the dithered
    # one, and not one that ffmpeg's format negotiation puts earlier in the
    # chain: from 32-bit integers that one drops the low bits, rounding
    # towards minus infinity, which is what 1.6.11 did to a 24-bit source;
    # from float, "none" rounds to the nearest step. "none" goes through
    # interleaved float: on an arm64 Mac, ffmpeg 9.1's NEON conversion from
    # planar float to 16 bits rounds towards minus infinity (a third of a
    # step came out as 0 and -1 on macos-latest), the one from interleaved
    # float to the nearest step, as everywhere else)
    if dither == "none":
        head = "aformat=sample_fmts=flt,aresample=48000"
    else:
        head = "aresample=48000" if not dither else \
            f"aformat=sample_fmts=fltp,aresample=48000:dither_method={dither}"
    tail = f"{head},aformat=sample_fmts={'s32' if bits == 24 else 's16'}:channel_layouts=stereo"
    return tail if bd or bits == 24 else tail + ",asetnsamples=n=80:p=0"


# DTS is copied as its core stream: DTS-HD extensions (which neither disc
# format takes as "DTS") are dropped; plain DTS passes unchanged
DTS_CORE = ["-bsf:a", "dca_core"]


def copy_args(title):
    """Encoder options for sound copied from the sources (audio_passthrough)."""
    return ["-c:a", "copy"] + (DTS_CORE if title.audio_codec == "dts" else [])


def audio_args(codec, bitrate, framing=True, channels=2, bits=16):
    """Encoder options. `framing=False` when the LPCM framing filter is
    already part of a -filter_complex chain (-af cannot be combined).
    channels=6 encodes 5.1 AC-3; fewer source channels are up-mixed by
    ffmpeg's default matrix (front channels only). bits=24: 24-bit LPCM
    (pcm_dvd from s32, the chain's lpcm_filter; §222)."""
    if codec == "lpcm" and bits == 24:
        return ["-c:a", "pcm_dvd", "-sample_fmt", "s32", "-ar", "48000", "-ac", "2"]
    if codec == "lpcm":
        return ["-c:a", "pcm_s16be", "-ar", "48000", "-ac", "2"] + \
            (["-af", LPCM_FRAME_FILTER] if framing else [])
    return ["-c:a", "ac3", "-b:a", str(bitrate), "-ar", "48000", "-ac", str(channels)]


# A title's own sound settings (DECISIONS §200): audio.delay_ms moves the
# sound against the picture, audio.loudness brings it to a loudness (EBU
# R128, two passes of loudnorm: measured first, then corrected with what was
# measured, linearly when it can be) and audio.gain_db raises or lowers it.
# The picture, the chapters and the subtitles keep their times.
LOUDNESS_TP = -1.5       # the highest true peak loudnorm leaves (dBTP)
LOUDNESS_LRA = 20        # the loudness range it keeps (1..20 in every ffmpeg)
# When oncemore raises the level (loudness, or a positive gain), a limiter at
# the end of the chain holds the peaks under full scale (DECISIONS §208):
# ffmpeg's alimiter, its look-ahead taken back (latency=1, so the sound keeps
# its place against the picture) and without its auto level (which would
# bring the sound up to 0 dBFS again). It works at 192 kHz, where the samples
# show the peaks between the 48 kHz ones. Its ceiling leaves room for what a
# lossy encoder adds to the peaks it is given, so what is decoded stays under
# -1 dBFS: measured on pink noise pushed 10 dB into the limiter, AC-3 added up
# to 0.9 dB and ffmpeg's AAC (the web version, MP4) 1.3 dB. (loudnorm's own
# true peak is -1.5 dBTP, so the limiter takes at most 0.5 dB off the peaks
# of a loudness that is not raised.)
LIMIT_DB = {"aac": -2.5}
LIMIT_DB_DEFAULT = -2.0


def limiter(codec):
    """The limiter for a sound encoded with `codec` (DECISIONS §208)."""
    db = LIMIT_DB.get(codec, LIMIT_DB_DEFAULT)
    return f"alimiter=limit={10 ** (db / 20):.6f}:level=0:latency=1"
_LOUDNESS = {}
_LOUDNESS_LOCK = threading.Lock()


def shift_filter(ms):
    """The sound `ms` milliseconds later (positive: silence before it) or
    earlier (negative: its start cut off); "" for 0."""
    if ms > 0:
        return f"adelay=delays={int(ms)}:all=1"
    if ms < 0:
        return f"atrim=start={-ms / 1000:.3f},asetpts=PTS-STARTPTS"
    return ""


def _loudnorm(target, measured=None):
    out = f"loudnorm=I={target:g}:TP={LOUDNESS_TP:g}:LRA={LOUDNESS_LRA}"
    if measured is None:
        return out + ":print_format=json"
    return out + (f":measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
                  f":measured_LRA={measured['input_lra']}"
                  f":measured_thresh={measured['input_thresh']}"
                  f":offset={measured['target_offset']}:linear=true")


def measure_loudness(inputs, graph, label, target):
    """loudnorm's first pass over the sound `label` of a filter graph: its
    measured loudness (a dict of loudnorm's input_* values and
    target_offset), or None for silence. Kept per command (the sources'
    sizes and times are in it), as audio_rates is."""
    key = (tuple(inputs), graph, label, target,
           tuple((os.path.abspath(x), os.path.getsize(x), os.stat(x).st_mtime_ns)
                 for x in inputs if os.path.isfile(x)))
    with _LOUDNESS_LOCK:
        if key in _LOUDNESS:
            return _LOUDNESS[key]
    fc = (graph + ";" if graph else "") + f"{label}{_loudnorm(target)}[lm]"
    p = tools.run([tools.find("ffmpeg"), "-hide_banner", "-nostdin"] + list(inputs) +
                  ["-filter_complex", fc, "-map", "[lm]", "-f", "null", "-"],
                  what="ffmpeg (measuring the loudness)")
    err = p.stderr.decode("utf-8", "replace") if isinstance(p.stderr, bytes) else p.stderr
    start = err.rfind("{")
    try:
        m = json.loads(err[start:err.rfind("}") + 1])
        float(m["input_i"]), float(m["input_tp"]), float(m["input_lra"])
        float(m["input_thresh"]), float(m["target_offset"])
    except (ValueError, KeyError):
        m = None
    if m is not None and not all(abs(float(m[k])) < 1e6 for k in ("input_i", "input_tp")):
        m = None              # (-inf: silence, nothing to bring up)
    with _LOUDNESS_LOCK:
        _LOUDNESS[key] = m
    return m


def sound_filters(title, measure=None):
    """The filters a title's sound settings add to a track's chain, each
    with its comma first ("" for a title with none, so its commands are as
    before). `measure()`: the track's measured loudness (measure_loudness),
    asked for only with audio.loudness."""
    parts = []
    ms = getattr(title, "audio_delay", 0) or 0
    if ms:
        parts.append(shift_filter(ms))
    target = getattr(title, "loudness", None)
    gain = getattr(title, "audio_gain", 0) or 0
    rate = 48000
    if target is not None and measure is not None:
        measured = measure()
        if measured is not None:
            # (loudnorm works at 192 kHz; back to the disc's 48 after the
            # limiter, which a loudness always has)
            parts.append(_loudnorm(target, measured))
            rate = 192000
    if gain:
        parts.append(f"volume={gain:g}dB")
    if limited(title):
        # (the peaks held at 192 kHz, near enough their true peak; §208)
        parts += ([] if rate == 192000 else ["aresample=192000"]) + \
            [limiter(getattr(title, "audio_codec", None)), "aresample=48000"]
    return "".join("," + x for x in parts)


def limited(title):
    """Whether a title's sound gets the limiter: oncemore changes its level
    (audio.loudness, or a positive audio.gain_db), so the peaks are held at
    under -1 dBFS (limiter, DECISIONS §208). A lower level alone needs none."""
    return getattr(title, "loudness", None) is not None or \
        (getattr(title, "audio_gain", 0) or 0) > 0


def audio_graph(title, probes, bd=False):
    """Inputs and filter_complex mapping every audio track of a title.

    Returns (extra_input_args, filter_complex, [output labels]). Input 0 is
    the title source; other sources are appended. Tracks whose stream does not
    exist (a source without audio) become silence; every track is padded so
    the output can be cut to the video length with -t. bd: for a
    Blu-ray (LPCM without the DVD's frames: lpcm_filter).
    """
    sources = [title.source]
    for tr in title.audio_tracks:
        if tr.source not in sources:
            sources.append(tr.source)
    extra = []
    for src in sources[1:]:
        extra += ["-i", src]
    chains, labels = [], []
    for k, tr in enumerate(title.audio_tracks):
        idx = sources.index(tr.source)
        have = probes[tr.source].get("audio_streams", 0)
        if tr.stream < have:
            src, stream = tr.source, tr.stream
            fx = sound_filters(title, lambda: measure_loudness(
                ["-i", src], "", f"[0:a:{stream}]", title.loudness))
            chain = f"[{idx}:a:{tr.stream}]aresample=48000{fx},apad"
        else:
            layout = "5.1" if title.audio_channels == 6 else "stereo"
            chain = f"anullsrc=channel_layout={layout}:sample_rate=48000"
        if title.audio_codec == "lpcm" and lpcm_filter(title, bd):
            chain += "," + lpcm_filter(title, bd)
        chains.append(f"{chain}[a{k}]")
        labels.append(f"[a{k}]")
    return extra, ";".join(chains), labels


def clip_fades(title):
    """(fade in, fade out) seconds of each clip of a title: a clip with
    transition "fade" goes to the next through black, half of its
    transition_duration fading out at its end and half fading in at the
    next one's start (picture and sound), so no clip changes length and the
    chapters at the clips' starts stay where they are (DECISIONS §182). A
    clip too short for both is given what it has, shared in proportion."""
    clips = title.clips
    out = [[0.0, 0.0] for _ in clips]
    for k, c in enumerate(clips[:-1]):
        if getattr(c, "transition", "cut") == "fade":
            half = c.transition_duration / 2
            out[k][1] = half
            out[k + 1][0] = half
    for c, f in zip(clips, out):
        total, dur = f[0] + f[1], c.duration or 0.0
        if total > dur:
            f[0], f[1] = (f[0] * dur / total, f[1] * dur / total) if total else (0.0, 0.0)
    return [tuple(f) for f in out]


def clip_graph(title, probes, disc, mode, video=True, audio=True, bd=False):
    """Inputs and filter_complex joining a title's clips (see DECISIONS §36).

    Every clip is cut from its file (-ss / -t before -i), converted to the
    disc format on its own (sizes and rates may differ between clips), and
    the pieces are joined with concat. A clip without sound gets silence of
    its length, so picture and sound stay together across the joins. A join
    is a cut, or a fade through black (clip_fades).
    A still picture is read as a video of its length (-loop 1) and fitted
    or cropped to the frame (fill_crop); it has no sound, so it gets silence.
    Returns (inputs, filter_complex, [output labels]): "[v]" for the
    picture, then "[a0]" for the sound. bd: for a Blu-ray (audio_graph)."""
    inputs, chains, pieces = [], [], []
    layout = "5.1" if title.audio_channels == 6 and title.audio_codec != "lpcm" else "stereo"
    fmt = f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts={layout}"
    num, den = title_fps(title, disc)
    tf = title_fit(title)
    fades = clip_fades(title)
    for k, c in enumerate(title.clips):
        info = probes[c.source]
        dur = c.duration
        fin, fout = fades[k]
        if c.still:
            inputs += tools.still_input(c.source) + [
                "-loop", "1", "-framerate", f"{num}/{den}", "-t", f"{dur:.6f}", "-i", c.source]
        else:
            inputs += ["-ss", f"{c.start:.6f}", "-t", f"{dur:.6f}", "-i", c.source]
        if video:
            # exactly the clip's frames: a short file is held on its last one
            frames = round(dur * num / den)
            if c.still:
                # (a picture's own fit, else the title's)
                fill = (c.fit or getattr(title, "fit", "fit")) == "fill"
                crop, pic = fill_crop(info, disc.dar) if fill else ("", info)
                fit = crop + fit_filter(pic, disc, mode=mode, pad_color=tf["pad_color"])
            else:
                fit = fit_filter(info, disc, mode=mode, ivtc=is_ivtc(title), **tf)
            fade = (f"fade=t=in:st=0:d={fin:.6f}," if fin else "") + \
                (f"fade=t=out:st={dur - fout:.6f}:d={fout:.6f}," if fout else "")
            chains.append(f"[{k}:v:0]setpts=PTS-STARTPTS,{fit},"
                          f"tpad=stop_mode=clone:stop_duration=1,trim=end_frame={frames},"
                          f"setpts=PTS-STARTPTS,{fade}format=yuv420p[v{k}]")
            pieces.append(f"[v{k}]")
        if audio:
            if info.get("audio_streams", 0) > 0:
                chain = f"[{k}:a:0]aresample=48000,asetpts=PTS-STARTPTS,{fmt},apad"
            else:
                chain = f"anullsrc=channel_layout={layout}:sample_rate=48000,{fmt}"
            afade = (f",afade=t=in:st=0:d={fin:.6f}" if fin else "") + \
                (f",afade=t=out:st={dur - fout:.6f}:d={fout:.6f}" if fout else "")
            chains.append(f"{chain},atrim=end={dur:.6f},asetpts=PTS-STARTPTS{afade}[s{k}]")
            pieces.append(f"[s{k}]")
    outs = (["[v]"] if video else []) + (["[cat]"] if audio else [])
    chains.append(f"{''.join(pieces)}concat=n={len(title.clips)}:v={int(video)}:a={int(audio)}"
                  + "".join(outs))
    labels = ["[v]"] if video else []
    if audio:
        tail = lpcm_filter(title, bd) if title.audio_codec == "lpcm" else ""
        tail = "," + tail if tail else ""
        fx = sound_filters(title, lambda: _measure_clips(title, probes, disc, mode))
        chains.append(f"[cat]anull{fx}{tail}[a0]")
        labels.append("[a0]")
    return inputs, ";".join(chains), labels


def _measure_clips(title, probes, disc, mode):
    """The measured loudness of a title's clips joined (their sound only)."""
    plain = dataclasses.replace(title, audio_codec="ac3", audio_delay=0, audio_gain=0.0,
                                loudness=None)
    inputs, graph, _ = clip_graph(plain, probes, disc, mode, video=False)
    return measure_loudness(inputs, graph, "[a0]", title.loudness)


def sound_only(info, title, disc):
    """The probe-like info of a title whose source is sound only: its
    picture is `title.picture` held still, or black (info["still"] is the
    picture's path, or None)."""
    num, den = disc.fps
    out = dict(info, has_video=True, fps=num / den, interlaced=False, still=title.picture,
               codec=None)
    if title.picture:
        pic = probe(title.picture)
        out.update(width=pic.get("width"), height=pic.get("height"), sar=pic.get("sar") or 1)
    else:
        out.update(width=disc.width, height=disc.height, sar=disc.dar * disc.height / disc.width)
    return out


def still_input(info, fps, duration, size):
    """ffmpeg input of a sound-only title's picture (sound_only): the still,
    or black of `size`, for `duration` seconds at `fps`."""
    num, den = fps
    if info.get("still"):
        return tools.still_input(info["still"]) + [
            "-loop", "1", "-framerate", f"{num}/{den}", "-t", f"{duration:.3f}", "-i", info["still"]]
    w, h = size
    return ["-f", "lavfi", "-i", f"color=c=black:s={w}x{h}:r={num}/{den}:d={duration:.3f}"]


DVD_MAX_VIDEO_BPS = 9_800_000
DVD_MAX_MUX_BPS = 10_080_000


def is_film(info, disc):
    """23.976 film on an NTSC disc (shown with pulldown)."""
    return disc.standard == "NTSC" and abs(float(info.get("fps") or 0)
                                           - FILM_FPS[0] / FILM_FPS[1]) < 0.01


def longest_gop(path, seconds=60):
    """The most pictures between two key frames in the first `seconds` of a
    file's video (its packets' key flags: nothing is decoded); None when
    ffprobe cannot tell."""
    cmd = [tools.find("ffprobe"), "-v", "error", "-read_intervals", f"%+{seconds}",
           "-select_streams", "v:0", "-show_entries", "packet=flags", "-of", "csv=p=0", path]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return None
    flags = [line.strip() for line in p.stdout.splitlines() if line.strip()]
    keys = [i for i, f in enumerate(flags) if "K" in f]
    if p.returncode != 0 or not keys:
        return None
    # (the last group may be cut off by the interval: not counted)
    return max([b - a for a, b in zip(keys, keys[1:])] or [len(flags) - keys[0]])


_RATES = {}
_RATES_LOCK = threading.Lock()


def audio_rates(path, stream=0):
    """(average, highest over a second) bit rate of audio stream `stream` of
    a file, from its packets' sizes (nothing is decoded; the whole file is
    read, so it is kept per file and its size and time); None when ffprobe
    cannot tell."""
    st = os.stat(path)
    key = (os.path.abspath(path), st.st_size, st.st_mtime_ns, stream)
    with _RATES_LOCK:
        if key in _RATES:
            return _RATES[key]
    cmd = [tools.find("ffprobe"), "-v", "error", "-select_streams", f"a:{stream}",
           "-show_entries", "packet=pts_time,size", "-of", "csv=p=0", path]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    except subprocess.TimeoutExpired:
        return None
    seconds, first, last = {}, None, None
    for line in p.stdout.splitlines():
        f = line.split(",")
        t, size = (_float(f[0]), int(f[1])) if len(f) >= 2 and f[1].strip().isdigit() \
            else (None, 0)
        if t is None:
            continue
        seconds[int(t)] = seconds.get(int(t), 0) + size * 8
        first = t if first is None else min(first, t)
        last = t if last is None else max(last, t)
    if p.returncode != 0 or not seconds or last <= first:
        return None
    out = (int(sum(seconds.values()) / (last - first)), max(seconds.values()))
    with _RATES_LOCK:
        _RATES[key] = out
    return out


def dvd_compliance(info, disc, audio_bps=0):
    """Why the picture of `info` (probe) cannot go on a `disc` DVD as it is
    (an empty list when it can): MPEG-2 4:2:0 at a DVD frame size of the
    disc's standard, its frame rate (or 23.976 film on NTSC, which gets its
    pulldown flags when copied) and aspect, GOPs no longer than DVD allows
    (`info["gop"]`, from longest_gop), at most 9.8 Mbit/s, and with the
    sound (`audio_bps`) within the 10.08 Mbit/s a DVD reads."""
    out = []
    if info.get("codec") != "mpeg2video":
        out.append(f"the video is {info.get('codec')}, not MPEG-2")
    if info.get("rotation"):
        out.append(f"the picture is turned {info['rotation']} degrees by its metadata")
    if info.get("pix_fmt") and info["pix_fmt"] != "yuv420p":
        out.append(f"the picture is {info['pix_fmt']}, not 4:2:0 (yuv420p)")
    if (info.get("width"), info.get("height")) not in ((disc.width, disc.height),
                                                        (704, disc.height), (352, disc.height)):
        out.append(f"the frame is {info.get('width')}x{info.get('height')}, not "
                   f"{disc.width}x{disc.height}")
    num, den = disc.fps
    rates = [num / den] + ([FILM_FPS[0] / FILM_FPS[1]] if disc.standard == "NTSC" else [])
    fps = float(info.get("fps") or 0)
    if not any(abs(fps - r) < 0.01 for r in rates):
        out.append(f"the frame rate is {fps:.3f}, not {num / den:.3f}")
    w, h = info.get("width") or 0, info.get("height") or 1
    dar = w * float(info.get("sar") or 1) / h
    if abs(dar - disc.dar) > 0.05 * disc.dar:
        out.append(f"the picture is {dar:.2f}:1, not {disc.aspect}")
    film = is_film(info, disc)
    gop = info.get("gop")
    most = gop_limits(FILM_FPS if film else disc.fps)[0]
    if gop and gop > most:
        out.append(f"a group of pictures is {gop} frames long (at most {most} on a DVD)")
    # a VBR stream in a program stream does not say its own rate: the
    # file's, less the sound's, is the most it can be
    vbps = info.get("video_bit_rate") or max(
        0, (info.get("bit_rate") or 0) - sum(a.get("bit_rate") or 0 for a in info.get("audio", [])))
    if vbps > DVD_MAX_VIDEO_BPS:
        out.append(f"the video bitrate is {vbps / 1e6:.1f} Mbit/s (at most 9.8)")
    elif vbps and audio_bps and vbps + audio_bps > DVD_MAX_MUX_BPS:
        out.append(f"the video ({vbps / 1e6:.2f} Mbit/s) and the sound "
                   f"({audio_bps / 1e6:.2f} Mbit/s) are more than the 10.08 Mbit/s a DVD reads")
    return out


def source_video_bps(info, bd=False):
    """The video bitrate of a source used as it is: the stream's, else the
    whole file's; for a bare stream that says neither, its size over its
    length, else the most a DVD (or, with bd, a Blu-ray) allows."""
    bps = info.get("video_bit_rate") or info.get("bit_rate")
    if bps:
        return bps
    path, duration = info.get("path"), info.get("duration")
    if path and duration and os.path.isfile(path):
        return int(os.path.getsize(path) * 8 / duration)
    return 40_000_000 if bd else DVD_MAX_VIDEO_BPS


def encode_title(title, info, disc, video_bps, out_path, work, two_pass=True,
                 on_progress=None, probes=None, frames=None):
    """Encode one title to a DVD-compliant MPEG-2 program stream. `frames`:
    exactly this many pictures (an angle, as many as its title's). A
    progressive picture oncemore encodes is flagged as one in an interlaced
    sequence, as a DVD's video is (pulldown.progressive_program_stream,
    DECISIONS §196); a picture copied as it is (`transcode` false) keeps
    its stream bit for bit."""
    _encode_title(title, info, disc, video_bps, out_path, work, two_pass, on_progress,
                  probes, frames)
    if getattr(title, "transcode", True):
        pulldown.progressive_program_stream(out_path)
    return out_path


def _encode_title(title, info, disc, video_bps, out_path, work, two_pass, on_progress,
                  probes, frames):
    if not info.get("has_video"):
        raise OncemoreError(f"title {title.id!r}: {title.source} has no video stream",
                            code="title_no_video", params={"title": title.id})
    duration = info["duration"]
    target = "ntsc-dvd" if disc.standard == "NTSC" else "pal-dvd"
    probes = dict(probes or {})
    probes.setdefault(title.source, info)
    mode = getattr(title, "video_mode", None) or "progressive"
    if title.clips:
        for c in title.clips:
            probes.setdefault(c.source, probe(c.source))
        return _encode_clips(title, disc, video_bps, out_path, work, two_pass, on_progress,
                             probes, duration, target, mode)
    extra, graph, labels = audio_graph(title, probes)
    inputs = ["-i", title.source] + extra
    if title.audio_passthrough:
        # AC-3 copied as it is: map the streams directly, no filter graph
        sources = [title.source] + [extra[i + 1] for i in range(0, len(extra), 2)]
        amap = []
        for tr in title.audio_tracks:
            amap += ["-map", f"{sources.index(tr.source)}:a:{tr.stream}"]
        acodec = copy_args(title)
    else:
        amap = ["-filter_complex", graph]
        for lab in labels:
            amap += ["-map", lab]
        acodec = audio_args(title.audio_codec, title.audio_bitrate, framing=False,
                            channels=title.audio_channels,
                            bits=getattr(title, "lpcm_depth", 16))
    if not getattr(title, "transcode", True):
        # already DVD video: the picture is copied, only the sound is made
        # (film gets its pulldown flags, as when it is encoded)
        if is_film(info, disc) or title.captions:
            _pulldown_mux(title, inputs, ["-map", "0:v:0", "-c:v", "copy"], amap, acodec,
                          duration, out_path, work, on_progress,
                          pulldown_flags=is_film(info, disc))
            return out_path
        # (pictures without a time of their own, in an .m2v or several to a packet,
        # get one: the DVD muxer starts no navigation pack at one without; §541)
        run_ffmpeg(["-fflags", "+genpts"] + inputs + ["-map", "0:v:0", "-c:v", "copy"] + amap + acodec +
                   ["-f", "dvd", "-muxrate", "10080000", "-packetsize", "2048",
                    "-t", f"{duration:.3f}", out_path],
                   duration, os.path.join(work, "logs", f"title-{title.id}.log"), on_progress,
                   cwd=work, what=f"ffmpeg (title {title.id}, picture copied)")
        return out_path
    vin = "0:v:0"
    if "still" in info:
        # sound only: the picture comes from its own input, after the sound's
        inputs += still_input(info, disc.fps, duration, (disc.width, disc.height))
        vin = f"{inputs.count('-i') - 1}:v:0"
    video = ["-map", vin, "-vf", fit_filter(info, disc, mode=mode, ivtc=is_ivtc(title),
                                            **title_fit(title))] + \
        _video_args(title, disc, video_bps, target, mode)
    if frames:
        video += ["-frames:v", str(frames)]
    passlog = os.path.join(work, f"{title.id}-pass")
    logdir = os.path.join(work, "logs")
    passes = 2 if two_pass else 1

    def prog(i):
        return (lambda f: on_progress((i + f) / passes)) if on_progress else None

    if two_pass:
        run_ffmpeg(inputs + video + ["-pass", "1", "-passlogfile", passlog, "-an",
                                     "-f", "null", os.devnull],
                   duration, os.path.join(logdir, f"title-{title.id}-pass1.log"), prog(0),
                   cwd=work, what=f"ffmpeg (title {title.id}, pass 1)")
        video += ["-pass", "2", "-passlogfile", passlog]
    if mode == "pulldown" or title.captions:
        _pulldown_mux(title, inputs, video, amap, acodec, duration,
                      out_path, work, prog(passes - 1), pulldown_flags=mode == "pulldown")
        return out_path
    run_ffmpeg(inputs + video + amap + acodec + ["-t", f"{duration:.3f}", out_path],
               duration, os.path.join(logdir, f"title-{title.id}.log"), prog(passes - 1),
               cwd=work, what=f"ffmpeg (title {title.id})")
    return out_path


def _encode_clips(title, disc, video_bps, out_path, work, two_pass, on_progress, probes,
                  duration, target, mode):
    """encode_title for a title made of clips: one filter graph joins them."""
    inputs, graph, _ = clip_graph(title, probes, disc, mode)
    _, vgraph, _ = clip_graph(title, probes, disc, mode, audio=False)
    _, agraph, _ = clip_graph(title, probes, disc, mode, video=False)
    acodec = audio_args(title.audio_codec, title.audio_bitrate, framing=False,
                        channels=title.audio_channels, bits=getattr(title, "lpcm_depth", 16))
    venc = _video_args(title, disc, video_bps, target, mode)
    # (an unused output of a filter graph is an error, hence the three graphs)
    vonly = ["-filter_complex", vgraph, "-map", "[v]"] + venc
    passlog = os.path.join(work, f"{title.id}-pass")
    logdir = os.path.join(work, "logs")
    passes = 2 if two_pass else 1

    def prog(i):
        return (lambda f: on_progress((i + f) / passes)) if on_progress else None

    if two_pass:
        run_ffmpeg(inputs + vonly + ["-pass", "1", "-passlogfile", passlog,
                                     "-f", "null", os.devnull],
                   duration, os.path.join(logdir, f"title-{title.id}-pass1.log"), prog(0),
                   cwd=work, what=f"ffmpeg (title {title.id}, pass 1)")
        venc += ["-pass", "2", "-passlogfile", passlog]
        vonly += ["-pass", "2", "-passlogfile", passlog]
    if mode == "pulldown" or title.captions:
        _pulldown_mux(title, inputs, vonly, ["-filter_complex", agraph, "-map", "[a0]"],
                      acodec, duration, out_path, work, prog(passes - 1),
                      pulldown_flags=mode == "pulldown")
        return out_path
    run_ffmpeg(inputs + ["-filter_complex", graph, "-map", "[v]", "-map", "[a0]"] + venc +
               acodec + ["-t", f"{duration:.3f}", out_path],
               duration, os.path.join(logdir, f"title-{title.id}.log"), prog(passes - 1),
               cwd=work, what=f"ffmpeg (title {title.id})")
    return out_path


def _video_args(title, disc, video_bps, target, mode):
    fps = title_fps(title, disc)
    # (the times its buttons change start VOBUs too, as chapters do: a
    # VOBU carries one set of buttons)
    keys, _ = chapter_points(sorted(set(title.chapters) | set(button_times(title))), fps)
    keyframes = key_frame_list(keys)
    video = ["-target", target,
             "-aspect", disc.aspect, "-b:v", str(video_bps),
             "-maxrate", str(peak_bitrate(title.audio_bps)), "-bufsize", "1835008",
             # fixed GOP grid so chapter key frames can be planned (see keyframe_plan)
             "-g", str(gop_limits(fps)[0]), "-sc_threshold", "1000000000"]
    if mode == "interlaced":
        # top field first comes from the frames (setfield=tff in the filter);
        # ffmpeg 7+ no longer has the -top option
        video += ["-flags", "+ilme+ildct", "-alternate_scan", "1"]
    elif mode == "pulldown":
        video += ["-r", f"{fps[0]}/{fps[1]}"]
    if keyframes:
        video += ["-force_key_frames", keyframes]
    video += _color_args(disc)
    return video


def key_frame_list(times):
    """-force_key_frames for pictures at `times` (exact frame times). ffmpeg
    makes a key frame of the first picture at or after each time, so a time
    written rounded up (180.0132 for 180.013166..., a third of the frames at
    29.97) made the next picture the key frame, a frame after the chapter's
    cell starts (DECISIONS §196): a time is written to the microsecond, and
    one that would round up is written a microsecond lower."""
    out = []
    for t in times:
        us = round(t * 1_000_000)
        if us / 1_000_000 > t:
            us -= 1
        out.append(f"{us // 1_000_000}.{us % 1_000_000:06d}")
    return ",".join(out)


def _pulldown_mux(title, inputs, video, amap, acodec, duration, out_path, work, progress,
                  pulldown_flags=True):
    """The picture goes to an elementary stream, gets its film pulldown flags
    (pulldown_flags) and its closed captions (title.captions), and is then
    muxed with the sound (the patched stream is the input after `inputs`)."""
    n = inputs.count("-i")   # (a sound-only title's still is one of `inputs` too)
    logdir = os.path.join(work, "logs")
    m2v = os.path.join(work, f"{title.id}.m2v")
    run_ffmpeg(inputs + video + ["-an", "-t", f"{duration:.3f}", "-f", "mpeg2video", m2v],
               duration, os.path.join(logdir, f"title-{title.id}.log"), progress,
               cwd=work, what=f"ffmpeg (title {title.id})")
    if pulldown_flags:
        pulldown.patch_file(m2v)
    if title.captions:
        schedule, _ = captions.load(title.captions, title.captions_offset)
        captions.inject_file(m2v, schedule)
    run_ffmpeg(inputs + ["-fflags", "+genpts", "-i", m2v, "-map", f"{n}:v:0", "-c:v", "copy"]
               + amap + acodec + ["-f", "dvd", "-muxrate", "10080000", "-packetsize", "2048",
                                  "-t", f"{duration:.3f}", out_path],
               duration, os.path.join(logdir, f"title-{title.id}-mux.log"), None,
               cwd=work, what=f"ffmpeg (title {title.id}, mux)")
    os.remove(m2v)


def extract_thumbnail(source, info, disc, time, size, out_path, log, fit=None):
    """Grab one frame at `time`, formatted like the encoded title (`disc` =
    the title's settings, `fit` its title_fit), and fit it into a `size` box
    of square pixels."""
    t = max(0.0, min(time, (info.get("duration") or time + 1) - 0.2))
    w, h = size
    vf = (fit_filter(info, disc, fps=False, **(fit or {})) +
          f",scale=iw*sar:ih,setsar=1,scale={w}:{h}:force_original_aspect_ratio=decrease,"
          f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1")
    tools.run([tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-ss", f"{t:.3f}",
               "-i", source, "-frames:v", "1", "-vf", vf, out_path], log=log,
              what="ffmpeg (thumbnail)", timeout=600)
    return out_path
