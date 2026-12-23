"""Blu-ray output: a BDMV folder of HD titles with chapters (DECISIONS §53).

ffmpeg encodes every title (H.264 with x264's Blu-ray settings, AC-3 or
LPCM sound) straight into a BDAV transport stream (.m2ts); that, the bitrate
plan, 720p and copied H.264 are here. The files a player navigates by
(index.bdmv, MovieObject.bdmv, the playlists and the clip information) and
the navigation itself are bdmvkit's (DECISIONS §108): `program` turns
the project into a bdmvkit Program, which bdmvkit writes.

The tests read every disc back with libbluray.
"""

import dataclasses
import os
import subprocess

from . import encode, h264disc, tools
from ._vendor.bdmvkit import m2ts as _bd_m2ts, nav as _nav, program as _program
from ._vendor.bdmvkit.errors import BdmvError
from ._vendor.bdmvkit.formats import (AUDIO_PID, CODECS, CODING_AC3, CODING_DTS, CODING_LPCM,
                                      FORMATS, TS_RATE,
                                      FORMATS_720, FRAMES, HEIGHT, IG_PID, MAX_VIDEO_BPS, PG_PID,
                                      PMT_PID, VBV_BUFFER, VIDEO_PID, WIDTH, lang3)
from ._vendor.bdmvkit.nav import parts_items
from .errors import OncemoreError, ProjectError
from .project import frame_at, title_fps

# (build, bdmenu and the tests use these from here)
from ._vendor.bdmvkit.formats import CODING_H264  # noqa: F401
from ._vendor.bdmvkit.hdmv import (  # noqa: F401
    add, goto, if_at_least, jump_title, movie_objects, play_pl, popup_off, rnd, set_streams,
    set_subtitles)
from ._vendor.bdmvkit.nav import COUNT_REG, PICK_REG, Piece  # noqa: F401
from ._vendor.bdmvkit.playlist import mpls  # noqa: F401

CAPACITY = {"BD25": 25_025_314_816, "BD50": 50_050_629_632}
MIN_VIDEO_BPS = 4_000_000      # below this an HD picture falls apart
MENU_AUDIO_BPS = 192_000       # a menu's or link transition's AC-3 sound
DISC_SAFETY = 0.03             # transport-stream overhead and some free space
BLACK_BPS = 36_000_000         # the black after a title (§488): much data, little to see
CRF = 19                       # a title's quality unless disc.bluray.quality says (§182)


# disc.bluray.video "720": 1280 x 720 progressive, at twice the disc's rate so
# that 50 / 59.94 frames a second stay as they are (film stays 23.976); the
# codes (FORMATS_720) and sizes (FRAMES) are bdmvkit's


def frame_size(disc):
    """(width, height) of the disc's Blu-ray picture."""
    return FRAMES[getattr(disc, "bluray_video", "1080")]


def bd_fps(fps, disc):
    """The rate a picture at `fps` (the disc's or a film title's) goes on the
    Blu-ray at: 720p doubles 25 and 29.97 (50 / 59.94 progressive)."""
    if getattr(disc, "bluray_video", "1080") == "720" and fps in ((25, 1), (30000, 1001)):
        return (2 * fps[0], fps[1])
    return fps


def bd_format(fps, disc):
    """(video_format, frame_rate) codes of a picture at `fps` (before bd_fps)."""
    table = FORMATS_720 if getattr(disc, "bluray_video", "1080") == "720" else FORMATS
    rate = bd_fps(fps, disc)
    if rate not in table:
        raise OncemoreError(f"{rate[0]}/{rate[1]} fps has no Blu-ray format")
    return table[rate]


def interlaced_format(fps, disc):
    """Whether pictures at `fps` go on the disc as 1080i (fields)."""
    return bd_format(fps, disc)[0] == 4


def hd_frame(disc, fps=None):
    """The HD picture of the disc's Blu-ray (an HDFrame) for pictures at `fps`."""
    w, h = frame_size(disc)
    return HDFrame(disc.standard, bd_fps(fps or disc.fps, disc), w, h)


@dataclasses.dataclass
class HDFrame:
    """Stands in for the Disc when fitting pictures: the 16:9 HD frame."""
    standard: str
    fps: tuple
    width: int = WIDTH
    height: int = HEIGHT
    aspect: str = "16:9"
    matrix: str = "bt709"

    @property
    def dar(self):
        return 16 / 9


# --------------------------------------------------------------------------
# planning and encoding
# --------------------------------------------------------------------------

def plan(items, capacity, menu_seconds=0.0, other_bytes=0, bigger=None, max_bps=None):
    """Highest video rate the titles may peak at so that they fit.

    items: (duration, audio bps) per title, or (duration, audio bps, video
    bps) for a picture used as it is (its own rate). Pictures are encoded at
    a constant quality and capped at this rate, so the disc is never
    overfilled. menu_seconds: the menus and link transitions, encoded at the
    same peak with AC-3 sound (MENU_AUDIO_BPS); other_bytes: files beside
    BDMV (disc.rom_files); bigger: the larger disc to suggest when it does
    not fit (None: none); max_bps: a lower cap than MAX_VIDEO_BPS (AVCHD's,
    §243). Returns {"max_bps", "estimated_bytes", "capacity",
    "warnings", "budget"}."""
    items = [(d, a, rest[0] if rest else None) for d, a, *rest in items]
    if sum(d for d, _, _ in items) <= 0:
        raise ProjectError("titles have zero total duration")
    total = sum(d for d, _, v in items if v is None)
    shared = total + menu_seconds
    usable = capacity * (1 - DISC_SAFETY) * 8 - sum(d * (a + (v or 0)) for d, a, v in items) \
        - menu_seconds * MENU_AUDIO_BPS - other_bytes * 8
    use = f"Use {bigger} or shorter titles." if bigger else "Use shorter titles."
    copied = sum(d * (a + v) for d, a, v in items if v) / 8
    if copied and (usable <= 0 or shared and usable / shared < MIN_VIDEO_BPS):
        size, disc = f"{copied / 1e9:.1f}", f"{capacity / 1e9:.1f}"
        raise ProjectError(f"content does not fit: the titles whose picture is used as it is take "
                           f"{size} of the disc's {disc} GB. Set transcode to encode them, or "
                           f"export them at a lower bitrate. {use}", code="not_fit_copy",
                           params={"size": size, "disc": disc})
    if usable <= 0:
        raise ProjectError("content does not fit: the sound, the files beside BDMV and the "
                           "titles whose picture is used as it is already take the whole "
                           f"disc. {use}", code="not_fit_full")
    fit = usable / shared if shared else MAX_VIDEO_BPS
    if fit < MIN_VIDEO_BPS:
        raise ProjectError(f"content does not fit: {shared / 60:.1f} min would need a video "
                           f"bitrate of {fit / 1e6:.2f} Mbit/s (minimum "
                           f"{MIN_VIDEO_BPS / 1e6:.0f}). {use}", code="not_fit",
                           params={"minutes": f"{shared / 60:.1f}", "rate": f"{fit / 1e6:.2f}",
                                   "min": f"{MIN_VIDEO_BPS / 1e6:.0f}"})
    peak = int(min(max_bps or MAX_VIDEO_BPS, fit))
    # the bit budget: each title at most (pictures are encoded at a constant
    # quality, up to the peak rate), the menus, the files beside BDMV
    titles = [int(d * ((peak if v is None else v) + a) / 8 * (1 + DISC_SAFETY))
              for d, a, v in items]
    menus = int(menu_seconds * (peak + MENU_AUDIO_BPS) / 8 * (1 + DISC_SAFETY))
    est = sum(titles) + menus + other_bytes
    return {"max_bps": peak, "estimated_bytes": int(min(est, capacity)), "capacity": capacity,
            "total_seconds": total, "warnings": [],
            "budget": {"titles": titles, "menus": menus, "other": int(other_bytes)}}


# --------------------------------------------------------------------------
# a source's H.264 picture used as it is
# --------------------------------------------------------------------------

class _Bits:
    """Reads an H.264 parameter set (emulation prevention bytes removed)."""

    def __init__(self, data):
        self.data, self.pos = data, 0

    def u(self, n):
        v = 0
        for _ in range(n):
            byte = self.data[self.pos >> 3] if self.pos >> 3 < len(self.data) else 0
            v = v << 1 | (byte >> (7 - (self.pos & 7))) & 1
            self.pos += 1
        return v

    def ue(self):
        zeros = 0
        while not self.u(1):
            zeros += 1
            if zeros > 31:
                raise ValueError("bad exp-Golomb code")
        return (1 << zeros) - 1 + self.u(zeros)

    def se(self):
        k = self.ue()
        return (k + 1) // 2 if k & 1 else -(k // 2)


HIGH_PROFILES = (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135)


def sps_frame_mbs_only(sps):
    """frame_mbs_only_flag of an H.264 sequence parameter set (the NAL unit,
    header byte included): 0 when the stream may hold fields, as a 1080i
    Blu-ray stream does (fields, or progressive frames coded as such)."""
    rbsp = sps[1:].replace(b"\0\0\3", b"\0\0")
    b = _Bits(rbsp)
    profile = b.u(8)
    b.u(16)                                  # constraint flags, level
    b.ue()                                   # seq_parameter_set_id
    if profile in HIGH_PROFILES:
        if b.ue() == 3:                      # chroma_format_idc
            b.u(1)
        b.ue(), b.ue()                       # bit depths
        b.u(1)
        if b.u(1):                           # seq_scaling_matrix_present_flag
            for k in range(8):
                if b.u(1):
                    last = nxt = 8
                    for _ in range(16 if k < 6 else 64):
                        if nxt:
                            nxt = (last + b.se()) % 256
                        last = nxt or last
    b.ue()                                   # log2_max_frame_num_minus4
    poc = b.ue()
    if poc == 0:
        b.ue()
    elif poc == 1:
        b.u(1), b.se(), b.se()
        for _ in range(b.ue()):
            b.se()
    b.ue(), b.u(1)                           # max_num_ref_frames, gaps allowed
    b.ue(), b.ue()                           # picture size in macroblocks
    return b.u(1)


def first_picture(path):
    """The first picture of the video of `path`, its H.264 as it is (Annex B,
    with the parameter sets); empty when it cannot be read."""
    cmd = [tools.find("ffmpeg"), "-v", "error", "-i", path, "-map", "0:v:0", "-c:v", "copy",
           "-bsf:v", "h264_mp4toannexb", "-frames:v", "1", "-f", "h264", "-"]
    try:
        return subprocess.run(cmd, capture_output=True, timeout=120).stdout
    except subprocess.TimeoutExpired:
        return b""


def coded_for_fields(path):
    """True when the H.264 video of `path` may hold fields (see
    sps_frame_mbs_only), False when it is frames only, None when it cannot
    be read."""
    data = first_picture(path)
    for nal in data.replace(b"\0\0\0\1", b"\0\0\1").split(b"\0\0\1")[1:]:
        if nal and nal[0] & 0x1F == 7:
            try:
                return not sps_frame_mbs_only(nal)
            except (ValueError, IndexError):
                return None
    return None


def headers_problem(path, fps, disc=None):
    """Why the headers of the H.264 of `path`, whole frames, cannot be
    written as a Blu-ray's at the title's rate `fps` (h264disc); None when
    they can."""
    data = first_picture(path)
    if not data:
        return "they cannot be read"
    try:
        fields = interlaced_format(fps, disc)
    except OncemoreError as e:
        return e.message
    return h264disc.why_not(data, bd_fps(fps, disc), fields)


# A picture used as it is gets its parameter sets where a Blu-ray stream has
# them: an MP4 / MKV source keeps them aside (and its SEI in the pictures),
# and the plain Annex B conversion puts them after the SEI, even before the
# delimiter. So the delimiters are dropped, the parameter sets put first in
# every key picture, and the muxer starts each picture with a new delimiter:
# AUD, SPS, PPS, SEI ..., slices (DECISIONS §77).
COPY_BSF = "h264_mp4toannexb,filter_units=remove_types=9,dump_extra=freq=keyframe"


def copy_compliance(info, fps, disc=None):
    """Why the picture of `info` (probe, with "gop" from encode.longest_gop
    and "fields" from coded_for_fields) cannot go on a Blu-ray as it is, at
    the title's rate `fps` (an empty list when it can; one of whole frames at
    29.97 or 25 has its headers written anew, h264disc, "headers": why they
    cannot be): H.264 High or Main
    profile up to level 4.1, 4:2:0, the disc's frame (1920x1080 square pixels
    or 1440x1080 at 4:3 pixels, as AVCHD cameras record; 1280x720 for a 720
    disc), one of the rates oncemore writes (23.976 progressive; 25 and 29.97
    as 1080i, coded for fields; 50 and 59.94 for 720p), a key frame at least
    every second, at most 40 Mbit/s."""
    out = []
    if info.get("codec") != "h264":
        return [f"the video is {info.get('codec')}, not H.264"]
    if info.get("profile") not in ("High", "Main"):
        out.append(f"the H.264 profile is {info.get('profile')}, not High or Main")
    if info.get("level", 0) > 41:
        out.append(f"the H.264 level is {info['level'] / 10:.1f} (at most 4.1)")
    if info.get("pix_fmt") and info["pix_fmt"] != "yuv420p":
        out.append(f"the picture is {info['pix_fmt']}, not 4:2:0 (yuv420p)")
    if info.get("rotation"):
        out.append(f"the picture is turned {info['rotation']} degrees by its metadata")
    if info.get("hdr"):
        # (a Blu-ray is SDR BT.709: the picture is tone-mapped instead; §200)
        out.append(f"the picture is HDR ({info['hdr'].upper()}), and a Blu-ray is SDR")
    w, h = frame_size(disc)
    size, sar = (info.get("width"), info.get("height")), float(info.get("sar") or 1)
    if not ((size == (w, h) and sar == 1) or (h == 1080 and size == (1440, 1080) and
                                             abs(sar - 4 / 3) < 0.01)):
        out.append(f"the frame is {size[0]}x{size[1]}, not {w}x{h} with square pixels" +
                   (" or 1440x1080 with 4:3 pixels" if h == 1080 else ""))
    num, den = rate = bd_fps(fps, disc)
    src = float(info.get("fps") or 0)
    table = FORMATS_720 if h == 720 else FORMATS
    if rate not in table or abs(src - num / den) > 0.01:
        out.append(f"the frame rate is {src:.3f}, not {num / den:.3f}")
    elif table[rate][0] == 4 and info.get("fields") is not True and \
            (info.get("fields") is None or info.get("headers")):
        out.append(f"{num / den:.3f} fps goes on a Blu-ray as 1080i, and the video's headers "
                   f"cannot say so ({info.get('headers') or 'they cannot be read'})")
    gop = info.get("gop")
    if not gop:
        out.append("its key frames cannot be found")
    elif gop > round(num / den):
        out.append(f"a group of pictures is {gop} frames long (a key frame at least every "
                   "second)")
    vbps = info.get("video_bit_rate") or max(
        0, (info.get("bit_rate") or 0) - sum(a.get("bit_rate") or 0 for a in info.get("audio", [])))
    if vbps > MAX_VIDEO_BPS:
        out.append(f"the video bitrate is {vbps / 1e6:.1f} Mbit/s (at most 40)")
    return out


def audio_codec_args(title, k):
    """Encoder options for audio output stream k of a title (DTS: its core,
    or the whole of a DTS-HD stream, build.inspect's title.dts_hd)."""
    if title.audio_passthrough:
        core = title.audio_codec == "dts" and not dts_hd(title, k)
        return [f"-c:a:{k}", "copy"] + ([f"-bsf:a:{k}", "dca_core"] if core else [])
    if title.audio_codec == "lpcm":
        # (16 or 24 bits, encode.lpcm_plan; pcm_bluray writes 24 from s32)
        fmt = "s32" if getattr(title, "lpcm_depth", 16) == 24 else "s16"
        return [f"-c:a:{k}", "pcm_bluray", f"-sample_fmt:a:{k}", fmt, f"-ar:a:{k}", "48000",
                f"-ac:a:{k}", "2"]
    return [f"-c:a:{k}", "ac3", f"-b:a:{k}", str(title.audio_bitrate), f"-ar:a:{k}", "48000",
            f"-ac:a:{k}", str(title.audio_channels)]


# The transport stream is muxed at a constant rate, the Blu-ray maximum the
# clip information gives (TS_RATE), so that ffmpeg's arrival time stamps
# (each packet's TP_extra_header) rise with the stream's clock and follow its
# PCR; without a rate ffmpeg counts them at 1 bit/s. The null packets it pads
# that rate with are left out as the file is written (drop_nulls): the time
# they stood for stays in the stamps of the packets after them (DECISIONS §195).
MUX_RATE = TS_RATE * 8
NULL_PID = 0x1FFF


def m2ts_args(out_path):
    """ffmpeg's output options for a BDAV stream (with run_ffmpeg's
    through=drop_nulls)."""
    return ["-f", "mpegts", "-mpegts_m2ts_mode", "1", "-muxrate", str(MUX_RATE),
            "-mpegts_pmt_start_pid", str(PMT_PID), out_path]


def drop_nulls(src, dst, chunk=192 * 8192):
    """Copy a BDAV stream from `src` to `dst` without its null packets."""
    rest = b""
    while True:
        data = src.read(chunk)
        if not data:
            break
        buf = rest + data
        end = len(buf) - len(buf) % 192
        keep, start = [], 0
        for off in range(0, end, 192):
            if buf[off + 5] & 0x1F == NULL_PID >> 8 and buf[off + 6] == NULL_PID & 0xFF:
                if start < off:
                    keep.append(buf[start:off])
                start = off + 192
        if start < end:
            keep.append(buf[start:end])
        dst.write(b"".join(keep))
        rest = buf[end:]
    dst.write(rest)


def key_times(chapters, fps):
    """Chapter starts snapped to frames: the pictures to make key frames."""
    num, den = fps
    frames = sorted({frame_at(t, fps) for t in chapters if t > 0})
    return [f * den / num for f in frames]


def video_args(title, disc, max_bps, fast):
    fps = title_fps(title, disc)
    try:
        bd_format(fps, disc)
    except OncemoreError as e:
        raise OncemoreError(f"title {title.id!r}: {e}") from None
    rate = bd_fps(fps, disc)
    return stream_video_args(fps, max_bps, fast, key_times(title.chapters, rate), disc,
                             crf=getattr(disc, "bluray_quality", CRF),
                             fields=picture_mode(title, disc) == "interlaced")


def picture_mode(title, disc):
    """How a title's picture goes on the Blu-ray (fit_filter's mode): film
    stays 23.976 frames ("pulldown", without flags); a 720 disc makes a
    progressive picture of every field ("fields"); on a 1080 disc a source
    with fields to keep (encode.video_mode "interlaced": 1080i, 480i, 576i,
    and 50p / 59.94p made fields) stays 1080i, top field first
    ("interlaced", DECISIONS §195); anything else is progressive frames in
    the 1080i stream."""
    if title.video_mode == "pulldown":
        return "pulldown"
    mode = "fields" if bd_fps(disc.fps, disc) != disc.fps else "progressive"
    if mode == "progressive" and title.video_mode == "interlaced" and \
            interlaced_format(disc.fps, disc):
        return "interlaced"
    return mode


def stream_video_args(fps, max_bps, fast, keys=(), disc=None, crf=None, fields=False,
                      filled=False):
    """x264 options for a Blu-ray video stream of pictures at `fps` (the disc's
    or a film title's; a 720 disc doubles 25 and 29.97); `keys`: times to make
    key frames (chapters, a menu's loop point); `crf`: the quality (the
    titles': disc.bluray_quality; None: CRF). A fast build is always 24. The
    peak rate (`max_bps`) still holds whatever the quality asks for. fields:
    the pictures are interlaced frames, top field first (picture_mode
    "interlaced"), coded as such; otherwise a 1080i stream holds progressive
    frames coded as fields. filled: at `max_bps` throughout instead of a
    quality (encode_black)."""
    interlaced = interlaced_format(fps, disc)
    fps = bd_fps(fps, disc)
    gop = round(fps[0] / fps[1])            # at most one second between key frames
    x264 = (f"bluray-compat=1:slices=4:aud=1:nal-hrd=vbr:keyint={gop}:min-keyint=1:"
            "force-cfr=1")
    if interlaced and fields:
        x264 += ":interlaced=1:tff=1:pic-struct=1"
    elif interlaced:
        x264 += ":fake-interlaced=1:pic-struct=1"
    if filled:
        # (High profile, which ultrafast alone is not; one thread, as several
        # share out a fixed rate by who is ahead: no two runs were the same)
        x264 += ":cabac=1:8x8dct=1:threads=1"
        rate = ["-b:v", str(max_bps)]
    else:
        rate = ["-crf", "24" if fast else str(CRF if crf is None else crf)]
    args = ["-c:v", "libx264", "-preset", "ultrafast" if fast else "medium",
            *rate, "-profile:v", "high", "-level", "4.1",
            "-maxrate", str(max_bps), "-bufsize", str(VBV_BUFFER), "-x264-params", x264,
            "-r", f"{fps[0]}/{fps[1]}", "-pix_fmt", "yuv420p", "-aspect", "16:9",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-forced-idr", "1"]
    if keys:
        args += ["-force_key_frames", encode.key_frame_list(keys)]
    return args


# -- the Mac's hardware encoder (disc.bluray.hardware_encoder, DECISIONS §235) --
# ffmpeg's h264_videotoolbox. It has none of x264's Blu-ray settings
# (bluray-compat, slices, nal-hrd, fake-interlaced, a constant quality), so:
# only progressive pictures (1080p 23.976, 720p) are given to it; it is asked
# for High profile level 4.1, a key frame at least every second and at each
# chapter, no B-frames (it cannot be told how many may follow each other),
# an average of 3/4 of the peak rate and the peak as its data rate limit; and
# what it made is read back (check_hardware_output) before it is kept.
HW_ENCODER = "h264_videotoolbox"
HW_AVERAGE = 0.75


def hardware_asked(disc):
    return bool(getattr(disc, "bluray_hardware", False))


def hardware_blocked(title, disc):
    """Why a title's picture cannot be made by the hardware encoder even on
    a Mac (None when it can): the picture is copied, or goes on the disc as
    1080i, which it cannot make."""
    if title.bd_copy:
        return "copy"
    if interlaced_format(title_fps(title, disc), disc):
        return "interlaced"
    return None


def hardware_for(title, disc):
    """Whether a title's picture is encoded with the hardware encoder: it is
    asked for, this ffmpeg has it, and the title can use it."""
    return hardware_asked(disc) and hardware_blocked(title, disc) is None and \
        tools.has_encoder(HW_ENCODER)


def hardware_video_args(title, disc, max_bps):
    """ffmpeg's options for a title's picture made by h264_videotoolbox."""
    fps = title_fps(title, disc)
    rate = bd_fps(fps, disc)
    gop = round(rate[0] / rate[1])
    # (the level as 41: the encoder's own option takes "4.1" by name and 41
    # as a number; ffmpeg's general one takes only the number)
    args = ["-c:v", HW_ENCODER, "-profile:v", "high", "-level", "41",
            "-b:v", str(int(max_bps * HW_AVERAGE)), "-maxrate", str(max_bps),
            "-bufsize", str(VBV_BUFFER), "-g", str(gop), "-bf", "0",
            "-r", f"{rate[0]}/{rate[1]}", "-pix_fmt", "yuv420p", "-aspect", "16:9",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
    keys = key_times(title.chapters, rate)
    if keys:
        args += ["-force_key_frames", encode.key_frame_list(keys)]
    return args


def idr_slices(path):
    """How many slices the first key picture of a file's H.264 video has
    (None when it cannot be read)."""
    cmd = [tools.find("ffmpeg"), "-v", "error", "-i", path, "-map", "0:v:0", "-c:v", "copy",
           "-bsf:v", "h264_mp4toannexb", "-frames:v", "1", "-f", "h264", "-"]
    try:
        data = subprocess.run(cmd, capture_output=True, timeout=120).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    n = sum(1 for nal in data.replace(b"\0\0\0\1", b"\0\0\1").split(b"\0\0\1")[1:]
            if nal and nal[0] & 0x1F == 5)
    return n or None


def hardware_problems(info, gop, max_bps, fps, disc):
    """What keeps a hardware-encoded picture (`info`: its probe; `gop`: its
    longest group of pictures) off a Blu-ray: [] when nothing does."""
    out = []
    if info.get("codec") != "h264":
        out.append(f"the video is {info.get('codec')}, not H.264")
    if info.get("profile") not in ("High", "Main"):
        out.append(f"the H.264 profile is {info.get('profile')}, not High")
    if (info.get("level") or 0) > 41:
        out.append(f"the H.264 level is {info['level'] / 10:.1f} (at most 4.1)")
    if info.get("pix_fmt") and info["pix_fmt"] != "yuv420p":
        out.append(f"the picture is {info['pix_fmt']}, not 4:2:0")
    w, h = frame_size(disc)
    if (info.get("width"), info.get("height")) != (w, h):
        out.append(f"the frame is {info.get('width')}x{info.get('height')}, not {w}x{h}")
    rate = bd_fps(fps, disc)
    if not gop:
        out.append("its key frames cannot be found")
    elif gop > round(rate[0] / rate[1]):
        out.append(f"a group of pictures is {gop} frames long (a key frame at least every "
                   "second)")
    vbps = info.get("video_bit_rate") or 0
    if vbps > max_bps * 1.05:
        out.append(f"the video averages {vbps / 1e6:.1f} Mbit/s, over the "
                   f"{max_bps / 1e6:.1f} it was given")
    return out


def check_hardware_output(title, path, disc, max_bps, probe=None, gop=None, slices=None):
    """Read back a title the hardware encoder made: an error when it is not
    Blu-ray video (the title is then not kept: turn the hardware encoder off),
    and the number of slices (x264 writes 4; one is played by most players
    but not by every one) for the caller's warning."""
    info = (probe or encode.probe)(path)
    gop = gop if gop is not None else encode.longest_gop(path)
    bad = hardware_problems(info, gop, max_bps, title_fps(title, disc), disc)
    if bad:
        raise OncemoreError(f"title {title.id!r}: the hardware encoder's picture is not "
                            f"Blu-ray video: {'; '.join(bad)}",
                            hint="Turn off the hardware encoder (disc.bluray.hardware_encoder) "
                                 "to encode it with x264.",
                            code="bd_hw_bad", params={"title": title.id, "why": "; ".join(bad)})
    return slices if slices is not None else idr_slices(path)


def copy_pictures(title, info, disc, run, warn=None):
    """run(through) with a copied picture's headers written as a Blu-ray's own
    (§478): said to be read at up to 24 Mbit/s when that is enough for all of
    it, at 40 when it is not."""
    rate = title_fps(title, disc)
    fps, fields = bd_fps(rate, disc), interlaced_format(rate, disc)
    if encode.source_video_bps(info, bd=True) <= h264disc.RATES[40] * 0.7:
        try:
            return run(h264disc.Rewriter(h264disc.Pictures(fps, fields, 40)))
        except h264disc.TooFast:
            pass
    pictures = h264disc.Pictures(fps, fields, 41)
    run(h264disc.Rewriter(pictures))
    if pictures.late and warn:
        warn(f"title '{title.id}': the copied picture has {pictures.late} picture(s) bigger than "
             "a player reads in time; one may stop for a moment there. Set transcode to encode it")


def encode_title(title, info, disc, max_bps, out_path, work, fast=False, on_progress=None,
                 probes=None, sups=(), popup=None, frames=None, warn=None):
    """Encode one title to a Blu-ray transport stream (.m2ts); `sups` are its
    subtitle tracks as PGS streams (pgs.write_sup), muxed in as they are;
    `popup` its pop-up menu as an IG stream (bdmenu.popup_stream; the caller
    marks it Interactive Graphics in the PMT, bdmenu.patch_ig_stream_type).
    `frames`: exactly this many pictures (an angle, as many as its title's,
    so that its pictures start and end with angle 1's; a source a little
    short has its last picture held to make them up)."""
    if not info.get("has_video"):
        raise OncemoreError(f"title {title.id!r}: {title.source} has no video stream",
                            code="title_no_video", params={"title": title.id})
    duration = info["duration"]
    hd = hd_frame(disc)
    mode = picture_mode(title, disc)
    probes = dict(probes or {})
    probes.setdefault(title.source, info)
    # (the DVD LPCM framing does not apply: pcm_bluray frames itself; its
    # bits and dither do, encode.lpcm_filter)
    plain = title if title.audio_codec == "lpcm" else dataclasses.replace(title, audio_codec="ac3")
    if title.clips:
        for c in title.clips:
            probes.setdefault(c.source, encode.probe(c.source))
        inputs, graph, labels = encode.clip_graph(plain, probes, hd, mode, bd=True)
        maps = ["-filter_complex", graph]
        for lab in labels:
            maps += ["-map", lab]
        tracks = 1
    else:
        extra, agraph, alabels = encode.audio_graph(plain, probes, bd=True)
        inputs = ["-i", title.source] + extra
        vf = encode.fit_filter(info, hd, mode=mode, ivtc=encode.is_ivtc(title),
                               **encode.title_fit(title))
        if frames:
            vf += ",tpad=stop_mode=clone:stop_duration=1"
        vin = "0:v:0"
        if "still" in info:
            # sound only: the picture comes from its own input, after the sound's
            inputs += encode.still_input(info, hd.fps, duration, (hd.width, hd.height))
            vin = f"{inputs.count('-i') - 1}:v:0"
        if title.audio_passthrough:
            sources = [title.source] + [extra[i + 1] for i in range(0, len(extra), 2)]
            maps = ["-map", vin] + ([] if title.bd_copy else ["-vf", vf])
            for tr in title.audio_tracks:
                maps += ["-map", f"{sources.index(tr.source)}:a:{tr.stream}"]
        elif title.bd_copy:
            maps = ["-filter_complex", agraph, "-map", vin]
            for lab in alabels:
                maps += ["-map", lab]
        else:
            maps = ["-filter_complex", f"[{vin}]{vf}[v];{agraph}", "-map", "[v]"]
            for lab in alabels:
                maps += ["-map", lab]
        tracks = len(title.audio_tracks)
    acodec = []
    for k in range(tracks):
        acodec += audio_codec_args(title, k)
    pids = ["-streamid", f"0:{VIDEO_PID}"]
    for k in range(tracks):
        pids += ["-streamid", f"{k + 1}:{AUDIO_PID + k}"]
    n_inputs = inputs.count("-i")
    for k, sup in enumerate(sups):
        inputs = inputs + ["-i", sup]
        maps = maps + ["-map", f"{n_inputs + k}:s:0"]
        pids += ["-streamid", f"{1 + tracks + k}:{PG_PID + k}"]
    if popup:
        n = inputs.count("-i")
        inputs = inputs + ["-f", "sup", "-i", popup]
        maps = maps + ["-map", f"{n}:0"]
        pids += ["-streamid", f"{1 + tracks + len(sups)}:{IG_PID}"]
    if sups or popup:
        acodec += ["-c:s", "copy"]
    video = ["-c:v", "copy", "-bsf:v", COPY_BSF] if title.bd_copy else \
        hardware_video_args(title, disc, max_bps) if hardware_for(title, disc) else \
        video_args(title, disc, max_bps, fast)
    if frames:
        video = video + ["-frames:v", str(frames)]

    def run(through):
        encode.run_ffmpeg(inputs + maps + video + acodec + pids +
                          ["-t", f"{duration:.3f}"] + m2ts_args(out_path),
                          duration, os.path.join(work, "logs", f"title-{title.id}-bd.log"),
                          on_progress, cwd=work, what=f"ffmpeg (title {title.id})",
                          through=through)
    if not title.bd_headers:
        run(drop_nulls)
        return out_path
    copy_pictures(title, info, disc, run, warn)
    return out_path


def encode_transition(path, info, disc, max_bps, out_path, work, fast=False, on_progress=None):
    """A link transition as a clip of its own: the HD picture and its sound
    (or silence) in AC-3, like a menu's."""
    duration = info["duration"]
    vf = encode.fit_filter(info, hd_frame(disc))
    graph = f"[0:v:0]{vf}[v];" + ("[0:a:0]aresample=48000,apad[a]" if info.get("has_audio")
                                   else "anullsrc=channel_layout=stereo:sample_rate=48000[a]")
    encode.run_ffmpeg(["-i", path, "-filter_complex", graph, "-map", "[v]", "-map", "[a]"] +
                      stream_video_args(disc.fps, max_bps, fast, disc=disc) +
                      ["-c:a", "ac3", "-b:a", "192000", "-ar", "48000", "-ac", "2",
                       "-streamid", f"0:{VIDEO_PID}", "-streamid", f"1:{AUDIO_PID}",
                       "-t", f"{duration:.3f}"] + m2ts_args(out_path),
                      duration, os.path.join(work, "logs",
                                             f"transition-{os.path.basename(out_path)}.log"),
                      on_progress, cwd=work, what=f"ffmpeg (transition {os.path.basename(path)})",
                      through=drop_nulls)
    return out_path


# --------------------------------------------------------------------------
# the black after a title (disc.bluray.end_black, DECISIONS §488)
# --------------------------------------------------------------------------
# A player reads a disc ahead of what it shows. One that goes on to the menu
# when the reading of a title ends, and not when its last picture has been
# shown, cuts what it holds then: 17 seconds of a show at 8 Mbit/s on the
# player this was seen on. What it holds is an amount of data, so the clip
# played after the title has as much data as the format lets pass in its few
# seconds: the picture is black with a noise of one step under black, which
# no screen shows and which takes the whole rate to code.


def black_titles(project):
    """{title id: (bd_fps rate, [the languages of its sound tracks])} of the
    titles that get the black after them: the ones a menu or a stop follows
    (bdmvkit's nav.tailed). Equal values share one clip on the disc."""
    if not project.disc.bluray_end_black:
        return {}
    ids = set(_nav.tailed(program(project)))
    return {t.id: (bd_fps(title_fps(t, project.disc), project.disc),
                   [lang for _, _, lang, _ in audio_streams(t)])
            for t in project.titles if t.id in ids}


def black_bps(tracks, cap=None):
    """The rate of its picture beside `tracks` sound tracks. cap: what an
    AVCHD title may have in all, less its own sound (avchd.video_cap)."""
    return BLACK_BPS if cap is None else max(1_000_000, min(BLACK_BPS, cap - tracks * MENU_AUDIO_BPS))


def black_bytes(project, cap=None):
    """What the disc's black clips take at most, for the plan: their rate and
    a decoder's buffer full, which x264 may spend at the start."""
    clips = {(rate, tuple(langs)) for rate, langs in black_titles(project).values()}
    bits = sum((black_bps(len(langs), cap) + len(langs) * MENU_AUDIO_BPS) *
               project.disc.bluray_end_black + VBV_BUFFER for _, langs in clips)
    return int(bits / 8 * (1 + 2 * DISC_SAFETY))


def encode_black(fps, tracks, disc, out_path, work, cap=None, on_progress=None):
    """The clip played after a title: disc.bluray_end_black seconds of black
    at the title's rate `fps` with `tracks` silent AC-3 tracks."""
    seconds = disc.bluray_end_black
    w, h = frame_size(disc)
    rate = bd_fps(fps, disc)
    pids = ["-streamid", f"0:{VIDEO_PID}"]
    for k in range(tracks):
        pids += ["-map", "1:a", "-streamid", f"{k + 1}:{AUDIO_PID + k}"]
    encode.run_ffmpeg(["-f", "lavfi", "-i",
                       f"color=c=black:s={w}x{h}:r={rate[0]}/{rate[1]},format=yuv420p,"
                       # (tagged: a newer ffmpeg converts a picture without tags to the
                       # colours it is to be coded in, and the noise is gone)
                       "noise=c0_seed=1:c0_strength=2:c0_flags=t+u,setparams=range=tv:"
                       "color_primaries=bt709:color_trc=bt709:colorspace=bt709",
                       "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                       "-map", "0:v"] + pids +
                      stream_video_args(fps, black_bps(tracks, cap), True, disc=disc, filled=True) +
                      ["-c:a", "ac3", "-b:a", str(MENU_AUDIO_BPS), "-ar", "48000", "-ac", "2",
                       "-t", str(seconds)] + m2ts_args(out_path),
                      seconds, os.path.join(work, "logs", f"{os.path.basename(out_path)}.log"),
                      on_progress, cwd=work, what="ffmpeg (the black after a title)",
                      through=drop_nulls)
    return out_path


# --------------------------------------------------------------------------
# the disc: the project as a bdmvkit Program
# --------------------------------------------------------------------------

def dts_hd(title, k):
    """("dtshd" or "dtshd_ma", rate) when sound track k keeps its DTS-HD."""
    return title.dts_hd[k] if k < len(title.dts_hd) else None


def audio_streams(title):
    """[(coding, channels, lang3, rate)] of a title's sound tracks."""
    if title.audio_codec == "lpcm" and not title.audio_passthrough:
        coding, channels = CODING_LPCM, 2
    elif title.audio_codec == "dts":
        coding, channels = CODING_DTS, title.audio_channels
    else:
        coding, channels = CODING_AC3, title.audio_channels
    n = 1 if title.clips else len(title.audio_tracks)
    out = []
    for k in range(n):
        hd = dts_hd(title, k)
        out.append((CODECS[hd[0]] if hd else coding, channels,
                    lang3(title.audio_tracks[k].lang if title.audio_tracks else None),
                    hd[1] if hd else 48000))
    return out


# what of a player's 48 Mbit/s the streams themselves may take: a 192-byte
# packet carries 184 bytes of them, and PES headers, PCR and the tables take
# about another 1 %
STREAMS_BPS = TS_RATE * 8 * 184 // 192 * 99 // 100


def title_max_bps(title, max_bps):
    """The highest video rate of a title: the plan's, less what its DTS-HD
    sound may take at its peak (title.audio_peak_bps), or its 24-bit LPCM
    (§216), so that the two stay within what a player reads."""
    peak = title.audio_peak_bps or (title.audio_bps if getattr(title, "lpcm_depth", 16) > 16
                                    and title.audio_codec == "lpcm" else 0)
    if not peak:
        return max_bps
    return min(max_bps, STREAMS_BPS - peak)


def scan_m2ts(path, video_pid=VIDEO_PID):
    """The key frames and the times of a clip (bdmvkit's scan)."""
    try:
        return _bd_m2ts.scan_m2ts(path, video_pid)
    except BdmvError as e:
        raise OncemoreError(e.message, code="library_failed",
                            params={"library": "bdmvkit", "detail": e.message}) from e


def picture_count(path):
    """How many pictures the video of an encoded .m2ts has (ffmpeg puts each
    in a packet of its own)."""
    out = subprocess.run([tools.find("ffprobe"), "-v", "error", "-select_streams", "v:0",
                          "-count_packets", "-show_entries", "stream=nb_read_packets",
                          "-of", "csv=p=0", path], capture_output=True, text=True)
    try:
        # (the stream is listed again under its program: the first line)
        return int(out.stdout.split()[0])
    except (ValueError, IndexError):
        raise OncemoreError(f"{os.path.basename(path)}: its pictures cannot be counted "
                            f"({out.stderr.strip()[:200]})") from None


def program(project, clips=None, menus=None, popups=(), transitions=None, angles=None, tails=None):
    """The project as a bdmvkit Program. clips: {title id: encoded .m2ts};
    menus: {menu id: {"m2ts", "still", "still_time", "loop_point", "audio"}}
    (bdmenu.encode_menu); popups: the ids of the titles whose clip carries a
    pop-up menu; transitions: {link transition video: encoded .m2ts};
    angles: {title id: [encoded .m2ts of its angles 2, 3, ...]} (bdmvkit
    0.12.0; §404); tails: {title id: the .m2ts of the black after it}
    (encode_black; bdmvkit 0.13.0). Without them it is the navigation alone
    (the commands of buttons, the objects)."""
    clips, menus, disc, angles = clips or {}, menus or {}, project.disc, angles or {}
    tails = tails or {}
    titles = []
    for t in project.titles:
        titles.append(_program.Title(
            t.id, clips.get(t.id), title_fps(t, disc), list(t.chapters),
            [_program.Audio(coding, channels, lang,
                            k < len(t.audio_tracks) and bool(t.audio_tracks[k].default), rate)
             for k, (coding, channels, lang, rate) in enumerate(audio_streams(t))],
            # (a forced track: bdmvkit 0.10.0 selects it, not shown, as the
            # title starts when none is the default; §241)
            [_program.Subtitle(lang3(s.lang), bool(s.default), **({"forced": True} if s.forced else {}))
             for s in t.subtitles],
            t.end_action, list(t.prohibit), popup=t.id in popups,
            hold=bool(t.slideshow and t.slideshow.advance == "manual"),
            # (only when it has some: a bdmvkit before 0.12.0 takes none)
            **({"angles": list(angles[t.id])} if angles.get(t.id) else {}),
            **({"tail": tails[t.id],
                "tail_audio": [_program.Audio(CODING_AC3, 2, lang)
                               for _, _, lang, _ in audio_streams(t)]} if tails.get(t.id) else {})))
    out_menus = []
    for m in project.menus:
        info = menus.get(m.id, {})
        out_menus.append(_program.Menu(
            m.id, info.get("m2ts"), no_angles(m), default=m.default_button,
            still=info.get("still", True), still_time=info.get("still_time"),
            loop_point=info.get("loop_point"), loop=m.loop, end=m.end_action,
            music=bool(info.get("audio")), prohibit=list(m.prohibit)))
    playlists = [_program.Playlist(x.id, [_program.PlaylistItem(it.title_id, it.first, it.last)
                                          for it in x.items], x.order, x.end_action)
                 for x in project.playlists]
    return _program.Program(titles, playlists, out_menus, disc.first_play, disc.title_key,
                            fps=disc.fps, video=getattr(disc, "bluray_video", "1080"),
                            transitions=dict(transitions or {}))


def no_angles(menu):
    """A menu's buttons for a Blu-ray, whose buttons cannot change angle:
    bdmvkit 0.12.0 writes a title's angles (§404) but has no navigation
    command or action that sets the angle, so only the remote's Angle key
    changes it. A button that picks an angle (angle:<n>) opens its menu
    again with itself selected, so it stays where it is (bdmenu.unsupported
    says so; §403, §410)."""
    return [dataclasses.replace(b, action=f"menu:{menu.id}:{b.id}")
            if b.action and b.action.startswith("angle:") else b for b in menu.buttons]


def Nav(project):
    """The disc's navigation (bdmvkit's nav.Navigation): its Blu-ray titles,
    the commands of every action and button, the movie objects."""
    return _nav.Navigation(program(project))


def disc_titles(project):
    """The Blu-ray titles in order and {action: title number}."""
    nav = Nav(project)
    return nav.titles, nav.numbers


def navigation(project, menus=None):
    """(objects, first play object, top menu object)."""
    nav = Nav(project)
    return nav.objects(menus), nav.first_play, nav.top_menu


def playlist_items(project, kind, ident, pieces):
    """(items, marks) of one Blu-ray title's playlist."""
    nav = Nav(project)
    return parts_items(_nav._parts(nav.program, nav, kind, ident, pieces))


def write_bdmv(project, clips, out_dir, menus=None, popups=(), transitions=None, angles=None,
               tails=None):
    """Write the BDMV folder (bdmvkit's nav.write_program); see `program`.
    The streams are moved into BDMV/STREAM."""
    try:
        out = _nav.write_program(program(project, clips, menus, popups, transitions, angles, tails),
                                 out_dir)
    except BdmvError as e:
        raise OncemoreError(e.message, code="library_failed",
                            params={"library": "bdmvkit", "detail": e.message}) from e
    return {"titles": out["titles"], "playlists": out["playlists"]}
