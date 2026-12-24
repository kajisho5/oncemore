"""Loading, validating and normalising project.oncemore.json.

`load_project()` turns the JSON into plain dataclasses with every default
filled in, every path resolved relative to the project file, and the
auto-generated chapter menus expanded into ordinary Menu objects. Everything
downstream (encoding, menus, authoring) only sees the normalised model.
"""

import dataclasses
import json
import math
import os
import re
import unicodedata
from dataclasses import dataclass, field
from importlib import resources

from . import navscript, schemalite
from . import slideshow
from .errors import ProjectError, issue

# A title's sound tracks: a DVD has 8 audio streams (dvdinfo's VTS_AST_ATRT
# holds 8); a Blu-ray 32 (a player's PSR 1 numbers the playing track 1 to
# 32), once bdmvkit reads a clip's program map table over several packets
# (bdmvkit 0.11.0, MAX_AUDIO_TRACKS); with an older bdmvkit a Blu-ray keeps
# the DVD's 8 (DECISIONS §252)
DVD_AUDIO_TRACKS = 8
try:
    from ._vendor.bdmvkit.formats import MAX_AUDIO_TRACKS as BD_AUDIO_TRACKS
except ImportError:
    BD_AUDIO_TRACKS = DVD_AUDIO_TRACKS

# A title's angles besides its source (angle 1): a DVD's angle block has 2 to
# 9 cells (§251), so 8 more; a Blu-ray play item counts its angles in an 8-bit
# field (bdmvkit 0.12.0's MAX_ANGLES, 255 with the source), so 254 more.
# BD_ANGLES is None with an older bdmvkit, which writes no angles (a Blu-ray
# build then leaves them out, as before §404)
DVD_ANGLES = 8
try:
    from ._vendor.bdmvkit.formats import MAX_ANGLES as _BD_MAX_ANGLES
    BD_ANGLES = _BD_MAX_ANGLES - 1
except ImportError:
    BD_ANGLES = None


# how a message names a title of each format: "a DVD title has at most ..."
FORMAT_NAMES = {"dvd": "a DVD", "bluray": "a Blu-ray", "avchd": "an AVCHD"}
DISC_NAMES = {"dvd": "a DVD", "bluray": "a Blu-ray", "avchd": "an AVCHD card"}

# Titles a disc and chapters a title can have (§358): 99 on a DVD (and an
# AVCHD card, whose own limit the public descriptions do not give); on a
# Blu-ray what the vendored bdmvkit allows (plan.MAX_TITLES, MAX_CHAPTERS:
# 999, the counts players are known to accept), which the schema allows.
DVD_TITLES = DVD_CHAPTERS = 99
try:
    from ._vendor.bdmvkit.plan import MAX_CHAPTERS as BD_CHAPTERS, MAX_TITLES as BD_TITLES
except ImportError:
    BD_TITLES = BD_CHAPTERS = DVD_TITLES


def title_limit(fmt):
    """The most titles a disc built as `fmt` can have."""
    return BD_TITLES if fmt == "bluray" else DVD_TITLES


def chapter_limit(fmt):
    """The most chapters a title built as `fmt` can have."""
    return BD_CHAPTERS if fmt == "bluray" else DVD_CHAPTERS


def audio_track_limit(fmt):
    """The most sound tracks a title can have when built as `fmt` ("dvd",
    "bluray", "avchd", "web"): 32 on a Blu-ray (see BD_AUDIO_TRACKS), 8 on
    a DVD and an AVCHD card (whose own limit the public descriptions do not
    give; the web version, which takes one track per title, is checked as
    a DVD)."""
    return BD_AUDIO_TRACKS if fmt == "bluray" else DVD_AUDIO_TRACKS


def angle_limit(fmt):
    """The most angles a title can have besides its source when built as
    `fmt`: 254 on a Blu-ray (BD_ANGLES), 8 on a DVD; an AVCHD card, whose
    build leaves angles out, and the web version are checked as a DVD."""
    return BD_ANGLES if fmt == "bluray" and BD_ANGLES else DVD_ANGLES

PROJECT_FILENAME = "project.oncemore.json"

STANDARDS = {
    # name: (width, height, frame rate as (num, den), dvdauthor format)
    "NTSC": (720, 480, (30000, 1001), "ntsc"),
    "PAL": (720, 576, (25, 1), "pal"),
}

# Bytes on a single-layer / dual-layer DVD±R (2048-byte sectors).
CAPACITY = {
    "DVD5": 2_295_104 * 2048,   # 4,700,372,992 B = 4.38 GiB
    "DVD9": 4_171_712 * 2048,   # 8,543,666,176 B = 7.96 GiB
}

DEFAULT_HIGHLIGHT = "#FFD400"
DEFAULT_SELECT = "#FF5A00"
DEFAULT_TEXT = "#FFFFFF"
DEFAULT_BG = "#101820"
DEFAULT_FONT_SIZE = 32
DEFAULT_MENU_SECONDS = 5.0
MAX_BUTTONS = 36
CHAPTERS_PER_PAGE = 6
# (the line under a chapter menu's selected picture, `selection: "line"`, in
# lines of the 480-line grid: two TV lines a field; DECISIONS §393)
LINE_H = 4
# a chapter menu's pictures a page -> (columns, rows) (DECISIONS §157)
CHAPTER_GRIDS = {1: (1, 1), 2: (2, 1), 3: (3, 1), 4: (2, 2), 5: (3, 2), 6: (3, 2), 7: (4, 2),
                 8: (4, 2), 9: (3, 3), 10: (4, 3), 11: (4, 3), 12: (4, 3)}


# --------------------------------------------------------------------------
# small parsers
# --------------------------------------------------------------------------

def parse_time(value):
    """Seconds from a number or "HH:MM:SS[.mmm]" / "MM:SS" / "SS" string."""
    if isinstance(value, bool):
        raise ValueError("time must be a number or string")
    if isinstance(value, (int, float)):
        if value < 0:
            raise ValueError("time must not be negative")
        return float(value)
    s = str(value).strip()
    if not re.fullmatch(r"([0-9]+:){0,2}[0-9]+(\.[0-9]+)?", s):
        raise ValueError(f"invalid time {value!r}")
    parts = s.split(":")
    secs = 0.0
    for p in parts:
        secs = secs * 60 + float(p)
    if len(parts) > 1 and any(float(p) >= 60 for p in parts[1:]):
        raise ValueError(f"invalid time {value!r}: minutes/seconds must be < 60")
    if not math.isfinite(secs):
        # (digits past what a float holds read as infinity: §397)
        raise ValueError(f"invalid time {_shown(s)!r}: too large for a number of seconds "
                         "(at most about 1.8e308)")
    return secs


def format_time(seconds):
    """Seconds -> "H:MM:SS.mmm" (dvdauthor accepts this)."""
    ms = seconds * 1000
    # (a time near the largest number a float holds is infinite in ms: §397)
    ms = int(round(ms)) if math.isfinite(ms) else int(seconds) * 1000
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h}:{m:02d}:{s:02d}.{ms:03d}"


def gop_limits(fps):
    """(max GOP length, min VOBU length) in frames for a frame rate.

    DVD-Video caps a GOP at 18 frames (NTSC) / 15 (PAL), and every VOBU (one
    GOP here) must last at least 0.4 s.
    """
    num, den = fps
    rate = num / den
    if rate < 24.5:
        # film with soft pulldown on NTSC: 14 pictures show as 35 fields (the
        # 36-field GOP limit); 10 pictures last 25 fields = 0.417 s
        return (14, 10)
    return (18, 12) if rate > 26 else (15, 10)


def keyframe_plan(chapter_frames, fps):
    """Frames that must be I-frames so every chapter starts its own VOBU.

    The encoder runs with a fixed GOP (scene-cut I-frames disabled), so after
    each forced key frame the next ones follow every `gop` frames. The GOP
    right before a chapter is the remainder and may be shorter than the
    minimum VOBU length, in which case dvdauthor merges it with the chapter's
    GOP and the chapter lands early. We split the last few GOPs of such a
    segment evenly instead (each between `minimum` and `gop` frames).
    """
    gop, minimum = gop_limits(fps)
    keys = set()
    prev = 0
    for c in chapter_frames:
        if c <= 0:
            continue
        keys.add(c)
        seg = c - prev
        rem = seg % gop
        if rem and rem < minimum:
            m = 1
            while gop * m + rem <= seg:
                total = gop * m + rem
                n = -(-total // gop)
                if total // n >= minimum:
                    sizes = [total // n + (1 if i < total % n else 0) for i in range(n)]
                    pos = c
                    for size in reversed(sizes[1:]):
                        pos -= size
                        keys.add(pos)
                    break
                m += 1
        prev = c
    return sorted(keys)


FILM_FPS = (24000, 1001)


def frame_at(t, fps):
    """The first frame that starts at or after `t` seconds. (Times are
    rounded to the microsecond, so a little slack: at 29.97 fps that rounding
    alone moves a start by up to 1/60000 of a frame.)"""
    num, den = fps
    return math.ceil(t * num / den - 1e-3)


def thumb_time(chapters, k, offset=1.0, end=None):
    """When a chapter's thumbnail is grabbed: `offset` seconds after its start
    (avoids black frames at cuts), but no later than half way through the
    chapter (disc.thumbnail_offset; DECISIONS §158). The last chapter ends at
    `end`, the title's length, once it is known (DECISIONS §171)."""
    start = chapters[k]
    if k + 1 < len(chapters):
        nxt = chapters[k + 1]
    elif end is not None and end > start:
        nxt = end
    else:
        nxt = start + 2.0 * max(1.0, offset)
    return start + min(offset, (nxt - start) / 2)


def retime_thumbs(project, title, end=None):
    """Once a title's chapters are known (clips measured, a slideshow fitted
    to its music), the thumbnails that follow a chapter start follow them;
    `end` is the title's length, when known."""
    for m in project.menus:
        for b in m.buttons:
            th = b.thumb
            if th and th.title_id == title.id and th.chapter is not None \
                    and th.chapter < len(title.chapters):
                th.time = thumb_time(title.chapters, th.chapter, th.offset, end)


def clip_starts(title):
    """Where each clip of a title begins on the title's timeline (seconds)."""
    out, t = [], 0.0
    for c in title.clips:
        out.append(round(t, 6))
        t += c.duration or 0.0
    return out


def source_at(title, time):
    """(file, time inside it) for a moment of the title: titles made of clips
    map it to the clip playing then."""
    if not title.clips:
        return title.source, time
    starts = clip_starts(title)
    k = max((i for i, s in enumerate(starts) if s <= time + 1e-6), default=0)
    c = title.clips[k]
    if c.still:
        return c.source, 0.0
    return c.source, c.start + (time - starts[k])


def slide_at(title, time):
    """The picture of a slideshow seen at `time`, as long as the slideshow is
    not rendered (a menu's preview and the simulator show it; a build renders
    it first): None once it is, and for any other title (DECISIONS §513)."""
    show = title.slideshow
    if not (show and show.slides) or os.path.isfile(title.source or ""):
        return None
    k = max((i for i, s in enumerate(show.starts()) if s <= time + 1e-6), default=0)
    return show.slides[k]


def title_fps(title, disc):
    """Frame rate the title is encoded at: 23.976 for soft pulldown, else the disc's."""
    return FILM_FPS if getattr(title, "video_mode", None) == "pulldown" else disc.fps


MIN_BUTTON_GAP = 1.0        # seconds between the times a title's buttons change


def button_times(title):
    """The times a title's buttons appear or go (but its start and end)."""
    out = {b.start for b in title.buttons if b.start > 0}
    out |= {b.end for b in title.buttons if b.end is not None}
    return sorted(out)


def button_stretches(title):
    """[(start, end)] over which the same buttons show (end None: the
    title's end), in order; empty stretches left out."""
    edges = sorted({0.0} | set(button_times(title)))
    out = []
    for a, b in zip(edges, edges[1:] + [None]):
        if any(x.start <= a and (x.end is None or b is not None and x.end >= b) for x in title.buttons):
            out.append((a, b))
    return out


def chapter_points(chapters, fps):
    """Chapter times snapped to frames, for encoding and authoring.

    Returns (keyframe_times, authoring_times). keyframe_times are the frames
    to force as I-frames (chapter starts plus helpers from keyframe_plan);
    authoring_times are passed to dvdauthor, which puts a chapter at the last
    VOBU starting at or before the given time, so we aim half a frame late.
    """
    num, den = fps
    frames = [frame_at(t, fps) for t in chapters]
    keys = [f * den / num for f in keyframe_plan(frames, fps)]
    marks = [0.0 if f == 0 else (f + 0.5) * den / num for f in frames]
    return keys, marks


def _shown(text, most=40):
    """A value as a message shows it: a long one cut, with its length."""
    return text if len(text) <= most else f"{text[:most - 10]}… ({len(text)} characters)"


def parse_bitrate(value):
    """bits/s from 192000, "192k", "5.5M"."""
    if isinstance(value, bool):
        raise ValueError("invalid bitrate")
    if isinstance(value, (int, float)):
        return int(value)
    m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)([kKmM]?)", str(value).strip())
    if not m:
        raise ValueError(f"invalid bitrate {value!r}")
    mult = {"": 1, "k": 1000, "K": 1000, "m": 1_000_000, "M": 1_000_000}[m.group(2)]
    bits = float(m.group(1)) * mult
    if not math.isfinite(bits):
        # (digits past what a float holds read as infinity: §397)
        raise ValueError(f"invalid bitrate {_shown(str(value).strip())!r}: too large "
                         "(at most about 1.8e308)")
    return int(round(bits))


def _plain(text):
    """Accented letters as their plain letters ("Café" -> "Cafe", with the
    accent written as one character or as a mark after the letter, §361)."""
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).translate(_LETTERS)


# letters that are not a plain letter with a mark, as their plain letters
_LETTERS = str.maketrans({"Æ": "AE", "æ": "ae", "Ø": "O", "ø": "o", "Œ": "OE", "œ": "oe",
                          "Ł": "L", "ł": "l", "Đ": "D", "đ": "d", "ı": "i"})


def normalize_label(label):
    """ISO 9660 / DVD volume label: A-Z 0-9 _, at most 32 characters (an
    accented letter becomes its plain letter, §361)."""
    s = re.sub(r"[^A-Z0-9_]", "_", _plain(label).upper())
    s = re.sub(r"_+", "_", s).strip("_") or "DVD_VIDEO"
    return s[:32]


def disc_name(label):
    """The name a computer shows for a disc whose label is more than A-Z,
    0-9 and _ ("さくら幼稚園 発表会"): the label as written when it is 1-32
    printable characters without emoji (what udfkit writes as the UDF
    logical volume name, DECISIONS §168), else None. Other spaces (the
    full-width one a Japanese input method types, a no-break space) become
    plain ones (DECISIONS §171). A character the name cannot hold (an
    emoji, or a rare kanji such as 𠮷, past U+FFFF) is left out and the
    rest kept: "発表会 🎂" is "発表会" (§361)."""
    name = "".join(" " if unicodedata.category(c) == "Zs" else c for c in label
                   if ord(c) <= 0xFFFF)
    if len(name) < len(label):
        # (what a left-out emoji leaves: its variation selector, its joiner,
        # the spaces either side of it made one)
        name = re.sub(" {2,}", " ", re.sub("[\u200d\ufe0f]", "", name))
    name = name.strip()
    if (1 <= len(name) <= 32 and name.isprintable() and name != normalize_label(name)):
        return name
    return None


def output_name(disc):
    """The file or folder name of a disc's image under output/: the disc's
    name as written ("さくら幼稚園 2026", Disc.name) when the label has
    letters the volume label cannot hold, with the characters a file name on
    macOS cannot hold (/ and :) made "_" and no dot first; else the volume
    label, as before (a Japanese label gave "2026.iso"; DECISIONS §193).
    The volume label itself is not changed."""
    name = disc.name
    if not name or name.isascii():
        return disc.label
    name = re.sub(r"[/:\\]", "_", whole(name)).lstrip(". ").rstrip(". ")
    return name or disc.label


def parse_action(s):
    """'menu:x' -> ('menu', 'x', None); 'menu:x:b' -> ('menu', 'x', 'b') (button b
    highlighted); 'chapter:t:2' -> ('chapter', 't', 2); 'stop';
    'audio:2' -> ('audio', None, 2); 'subtitle:off' -> ('subtitle', None, 0);
    'angle:2' -> ('angle', None, 2);
    'playall' -> ('playall', None, None); 'playlist:p' -> ('playlist', 'p', None);
    'resume' -> ('resume', None, None); 'lastmenu' -> ('lastmenu', None, None)."""
    if s in ("stop", "playall", "resume", "lastmenu"):
        return (s, None, None)
    kind, _, rest = s.partition(":")
    if kind == "chapter":
        tid, _, n = rest.rpartition(":")
        # (no format has a chapter past 999: a number of more digits is
        # taken as 10000, which every check refuses, and is not read with
        # int(), which stops at 4300 digits with a ValueError; §397)
        return ("chapter", tid, int(n) if len(n) <= 4 else 10_000)
    if kind == "angle":
        return ("angle", None, int(rest))
    if kind in ("audio", "subtitle"):
        return (kind, None, 0 if rest == "off" else int(rest))
    if kind == "menu":
        mid, _, button = rest.partition(":")
        return ("menu", mid, button or None)
    return (kind, rest, None)


def page_id(menu_id, n):
    """The id of page n of a menu with pages (page 1 is the menu itself)."""
    return menu_id if n == 1 else f"{menu_id}~{n}"


def resolve_pages(project):
    """menu:<id>:<button> where the button is on another page of the menu
    than the first: that page."""
    where = {}
    for m in project.menus:
        if m.page_of:
            for b in m.buttons:
                where.setdefault((m.page_of, b.id), m.id)

    def fix(action):
        if not action or not action.startswith("menu:"):
            return action
        _, mid, button = parse_action(action)
        page = where.get((mid, button))
        return f"menu:{page}:{button}" if button and page else action

    d = project.disc
    d.first_play, d.title_key = fix(d.first_play), fix(d.title_key)
    for stmts in project.scripts.values():
        for play in navscript.plays(stmts):
            play.action = fix(play.action)
    for t in project.titles:
        t.end_action = fix(t.end_action)
    for pl in project.playlists:
        pl.end_action = fix(pl.end_action)
    for m in project.menus:
        m.end_action = fix(m.end_action)
        for b in m.buttons:
            if b.action.startswith("menu:") or (b.override or "").startswith("menu:"):
                # (a button on every page is one object: each page gets its own)
                i = m.buttons.index(b)
                m.buttons[i] = dataclasses.replace(b, action=fix(b.action),
                                                   override=fix(b.override))


# --------------------------------------------------------------------------
# model
# --------------------------------------------------------------------------

TRANSITION_ACTIONS = ("menu", "title", "chapter", "playlist", "playall")


def transition_key(button):
    """What a button with a link transition does: buttons that play the same
    video and then do the same share one transition on the disc."""
    return (button.transition, button.action, button.override, button.audio, button.subtitle)


# LPCM's bits and dither (audio.lpcm_bits, audio.dither; encode.lpcm_plan)
LPCM_BITS = ("auto", 16, 24)
DITHERS = ("triangular", "triangular_hp", "shibata", "none")

# a chapter menu's keys that are one title's alone: never in disc.chapter_menu (§338)
CM_OWN_KEYS = ("id", "title", "back", "return_to", "thumbnail_offset", "pages")

@dataclass
class Disc:
    words = ""      # (no field: the characters its menus may draw, which choose the font its labels are measured with; §517)
    label: str
    standard: str
    aspect: str
    target: str
    first_play: str
    name: str = None           # the label in any letters, for computers (disc_name)
    written: str = None        # the label as written, its spaces made one (the web version's page title)
    font: str = None
    video_bitrate: int = None  # None = auto
    subtitle_style: dict = None
    title_key: str = None      # target of the remote's Title key (None = first menu)
    rom_files: list = field(default_factory=list)   # DVD-ROM content next to VIDEO_TS
    bluray_target: str = "BD25"   # disc size when building a Blu-ray
    bluray_video: str = "1080"    # the Blu-ray's picture: "1080" or "720" (50 / 59.94p)
    bluray_quality: int = 19      # the Blu-ray titles' x264 CRF (lower: better, bigger)
    bluray_hardware: bool = False  # the titles' picture by the Mac's encoder (§235)
    bluray_end_black: int = 8     # seconds of black after a title that goes on to a menu (§488)
    web_height: int = 720         # the web version's titles: lines (480, 720, 1080)
    web_quality: int = 21         # ... their x264 CRF
    web_audio_bitrate: int = 160_000   # ... their AAC sound
    subtitles_off: bool = False   # subtitles off from the start (unless a track is the default)
    format: str = "dvd"           # the authoring mode: what a build makes unless told otherwise
    layer_break: tuple = None     # DVD9: (title id, chapter); None = the first that works
    thumbnail_offset: float = 1.0  # a chapter thumbnail: seconds after the chapter's start
    output_folder: str = None     # where the app writes builds (None: <project>/output; §200)
    burn_speed: object = None     # the app's burn: "max" or a speed (None: the writer's own)

    @property
    def width(self):
        return STANDARDS[self.standard][0]

    @property
    def height(self):
        return STANDARDS[self.standard][1]

    @property
    def fps(self):
        return STANDARDS[self.standard][2]

    @property
    def capacity(self):
        return CAPACITY[self.target]

    @property
    def dar(self):
        a, b = self.aspect.split(":")
        return int(a) / int(b)


@dataclass
class AudioTrack:
    source: str          # file to take the audio from (default: the title source)
    stream: int = 0      # index among that file's audio streams
    lang: str = None     # ISO 639-1 code
    default: bool = False  # the disc starts with this track (DECISIONS §101)


@dataclass
class SubtitleTrack:
    file: str
    lang: str = None
    default: bool = False
    position: str = "bottom"
    color: str = None
    offset: float = 0.0        # seconds taken off every subtitle's time
    forced: bool = False       # forced subtitles: shown with subtitles off (DECISIONS §241)
    style: dict = None         # this track's own size, margin, outline width, pitch, alignment (§338)


@dataclass
class Clip:
    source: str
    start: float = 0.0       # "in" inside the file
    end: float = None        # "out" inside the file (None = its end)
    duration: float = None   # resolved from the file by build.inspect
    hold: float = None       # a still picture: seconds it is shown (None = a video)
    fit: str = None          # a still picture: "fit" (whole, bars around) or "fill" (cropped);
                             # None: the title's
    transition: str = "cut"  # to the next clip: "cut" or "fade" (through black)
    transition_duration: float = 0.5   # a fade: seconds, half out and half in

    @property
    def still(self):
        return self.hold is not None


IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif", ".tga")
STILL_DEFAULT = 5.0


def is_image(path):
    return os.path.splitext(path or "")[1].lower() in IMAGE_EXTS


@dataclass
class TitleButton:
    """A button over a title's picture (DVD): an area of the picture
    (x, y, width, height in the disc's pixels) the viewer can select and
    press from `start` to `end` (seconds; None: the title's end)."""
    id: str
    start: float
    end: float
    x: int
    y: int
    width: int
    height: int
    action: str


@dataclass
class Title:
    id: str
    name: str
    source: str
    chapters: list
    audio_codec: str = "ac3"
    audio_bitrate: int = 192_000
    audio_channels: int = 2  # 2 = stereo, 6 = 5.1 (AC-3 or DTS)
    audio_channels_given: bool = False   # audio.channels written (no 5.1 note: §363)
    end_action: str = "stop"
    number: int = 0  # 1-based title number on the disc
    audio_tracks: list = field(default_factory=list)
    subtitles: list = field(default_factory=list)
    aspect: str = None       # display aspect of this title (default: the disc's)
    titleset: int = 1        # DVD titleset (VTS) holding this title
    global_number: int = 0   # title number as players show it (VMGM order)
    remote_menu: str = None  # menu id the Menu key opens during this title
    slideshow: object = None  # slideshow.Slideshow when made from pictures
    video_bitrate: int = None   # this title's own video bitrate (None = shared)
    web_quality: int = None     # its own x264 CRF in the web version and MP4 (None = disc.web; §338)
    audio_passthrough: bool = False   # copy AC-3 (DTS: always) from the sources
    chapter_names: list = field(default_factory=list)    # per chapter, or None
    # per chapter: its name on two lines, where a person broke it, or None (§448)
    chapter_breaks: list = field(default_factory=list)
    chapter_posters: list = field(default_factory=list)  # thumbnail time per chapter, or None
    scan: str = "auto"       # "auto" | "progressive" | "interlaced" | "pulldown" | "ivtc"
    transcode: bool = True   # False: a DVD-compliant MPEG-2 source's picture is used as it is
    picture: str = None      # a sound-only source: the still shown meanwhile (None = black)
    clips: list = field(default_factory=list)   # Clip, when made of several videos
    clip_chapters: bool = False   # a chapter at every clip (set once clip lengths are known)
    video_mode: str = None   # what `scan` resolved to for the source (set by build.inspect)
    bd_copy: bool = False    # Blu-ray: the source's H.264 picture is used as it is (build.inspect)
    bd_headers: bool = False    # ... with its headers written as a Blu-ray's (h264disc, §478)
    # Blu-ray: per sound track, ("dtshd" or "dtshd_ma", sampling rate) of DTS-HD
    # copied with its extensions, else None; and the tracks' highest rate over
    # a second when one is (build.inspect)
    dts_hd: list = field(default_factory=list)
    audio_peak_bps: int = 0
    captions: str = None     # DVD line-21 closed captions: a .scc file, or subtitles sent as captions
    captions_offset: float = 0.0   # taken off the captions' times (a file timed from 01;00;00;00)
    prohibit: list = field(default_factory=list)   # remote keys the title does not allow (uops.NAMES)
    angles: list = field(default_factory=list)     # more views of the scene (files), the source is angle 1
    buttons: list = field(default_factory=list)    # DVD: TitleButton over the picture
    button_highlight: str = DEFAULT_HIGHLIGHT       # their area when selected
    button_select: str = DEFAULT_SELECT             # ... and when pressed
    fit: str = "fit"         # a picture of another shape: "fit" (bars around) or "fill" (cropped)
    background_color: str = None   # the bars' colour, #RRGGBB (None: black)
    audio_delay: int = 0     # ms the sound is moved later (negative: earlier; DECISIONS §200)
    audio_gain: float = 0.0  # dB the sound is raised (negative: lowered)
    loudness: float = None   # LUFS the sound is brought to (None: as it is)
    loudness_from_disc: bool = False   # ... taken from disc.audio, not the title's own (§377)
    tone_map: bool = True    # an HDR picture is tone-mapped to SDR
    # LPCM (DECISIONS §216): the bits asked for ("auto", 16 or 24) and the
    # dither (None: triangular when the sound is reduced); the bits and
    # dither_method a build writes (build.inspect, encode.lpcm_plan)
    lpcm_bits: object = "auto"
    dither: str = None
    lpcm_depth: int = 16
    lpcm_dither: str = None

    @property
    def track_bps(self):
        # LPCM 48 kHz / 16 or 24 bit / stereo (5.1 is AC-3 only)
        return 96_000 * self.lpcm_depth if self.audio_codec == "lpcm" else self.audio_bitrate

    @property
    def audio_bps(self):
        """All audio tracks together."""
        return self.track_bps * max(1, len(self.audio_tracks))


@dataclass
class Animate:
    """An object coming in once, from `start` seconds into the menu over
    `duration`: from (dx, dy) away, at `scale` (pictures), faded in from
    clear (`fade`), to where and as it is."""
    start: float = 0.0
    duration: float = 1.0
    dx: int = 0
    dy: int = 0
    scale: float = 1.0
    fade: bool = False
    # key frames instead (§247): ((t, dx, dy, opacity), ...), times rising;
    # the object moves and fades between them, linearly, from where it is placed
    keys: tuple = None

    @property
    def end(self):
        return self.start + self.duration


@dataclass
class Text:
    text: str
    x: int
    y: int
    size: int
    color: str
    font: str = None           # own font file (None = the disc font)
    outline: str = None
    outline_width: int = 2
    shadow: str = None
    shadow_offset: int = 3
    bold: bool = False         # the bold face of its font's family
    italic: bool = False       # the italic face of its font's family
    letter_spacing: int = 0    # pixels added between its characters
    kerning: bool = True       # the font's kerning pairs (False: plain advances)
    rotate: float = 0.0        # degrees clockwise about its centre
    flip: str = None           # "horizontal" | "vertical" | "both" (before the rotation)
    align: str = "left"        # lines of a paragraph: "left" | "center" | "right"
    line_spacing: int = 0      # pixels added between its lines
    page: int = 0              # menus with pages: the page it is on (0 = every page)
    width: int = None          # lines broken to fit this many pixels across (§103)
    height: int = None         # ... vertical text: columns broken to fit this many down
    vertical: bool = False     # lines are columns, right to left
    underline: bool = False
    strikethrough: bool = False
    animate: Animate = None    # comes in on a motion of its own (the menu is then motion)


@dataclass
class Shape:
    x: int
    y: int
    w: int
    h: int
    color: str = "#00000080"
    rotate: float = 0.0
    flip: str = None
    page: int = 0


@dataclass
class Adjust:
    """A picture's own adjustments, before it is placed: `crop` (x, y, w, h)
    as fractions of its size, brightness (-1..1), contrast and saturation
    (1 = as it is)."""
    crop: tuple = None
    brightness: float = 0.0
    contrast: float = 1.0
    saturation: float = 1.0


@dataclass
class Picture:
    """A picture on a menu that is not a button (a logo, a photo)."""
    file: str
    x: int
    y: int
    w: int
    h: int
    opacity: float = 1.0
    rotate: float = 0.0
    flip: str = None
    page: int = 0
    adjust: Adjust = None
    animate: Animate = None


@dataclass
class PlaylistItem:
    title_id: str
    first: int = 1        # first chapter (1-based)
    last: int = None      # last chapter, inclusive (None = to the end of the title)


@dataclass
class Playlist:
    id: str
    name: str
    items: list
    end_action: str = "stop"
    order: str = "sequential"   # "random" (as many picks, repeats allowed) | "shuffle" (each once)


@dataclass
class Thumb:
    title_id: str
    time: float
    x: int
    y: int
    w: int
    h: int
    animated: bool = False     # plays the chapter (motion chapter menus)
    chapter: int = None        # the chapter (0-based) whose start the time follows
    mask: str = None           # "rounded" | "ellipse": the shape it is cut to
    mask_image: str = None     # a picture whose opaque pixels show it (still thumbnails)
    offset: float = 1.0        # seconds after the chapter's start it is grabbed


@dataclass
class HighlightArea:
    """A highlight drawn in the editor: a rectangle or an ellipse on the
    720-wide grid, filled or just its outline."""
    x: int
    y: int
    w: int
    h: int
    form: str = "rectangle"    # "rectangle" | "ellipse"
    filled: bool = True


@dataclass
class Button:
    id: str
    label: str
    x: int
    y: int
    action: str
    size: int
    color: str
    nav: dict = field(default_factory=dict)
    thumb: Thumb = None
    image: str = None          # image button: picture instead of the label
    auto_activate: bool = False
    font: str = None
    outline: str = None
    outline_width: int = 2
    shadow: str = None
    shadow_offset: int = 3
    bold: bool = False
    italic: bool = False
    letter_spacing: int = 0
    kerning: bool = True
    underline: bool = False    # a line under its words, always there (DECISIONS §484)
    strikethrough: bool = False
    highlight_image: str = None  # picture whose opaque pixels are the highlight
    width: int = None          # its width on the 720-wide grid (None = natural)
    highlight: str = "frame"   # image buttons: "frame" | "shape" | "drawn";
    #                            text buttons: "underline" | "shape" | "frame" | "drawn"
    area: HighlightArea = None  # the drawn highlight ("drawn")
    override: str = None       # end action of the title this button plays, instead of its own
    audio: int = None          # audio stream (1-based) to switch to with the action
    subtitle: int = None       # subtitle stream (1-based, 0 = off) to switch to with the action
    transition: str = None     # video played after the button is pressed, before its link
    transition_effect: str = None   # ... or one oncemore makes: a slideshow transition's name (§246)
    transition_duration: float = 1.0  # ... its length, seconds
    rotate: float = 0.0        # its label or picture turned about its centre (degrees clockwise)
    flip: str = None           # ... and mirrored first: "horizontal" | "vertical" | "both"
    page: int = 0              # menus with pages: the page it is on (0 = every page)


@dataclass
class Menu:
    id: str
    background: str
    background_color: str
    audio: str
    duration: float
    highlight_color: str
    select_color: str
    texts: list
    buttons: list
    generated: bool = False
    number: int = 0  # 1-based menu PGC number inside the titleset
    background_video: str = None
    background_adjust: Adjust = None   # crop / brightness / contrast / saturation of either
    loop: int = None           # None = forever, else plays before end_action
    loop_point: float = 0.0    # repeats start here (the part before is an intro)
    end_action: str = "stop"   # after the last loop
    default_button: str = None
    remember_button: bool = True
    shapes: list = field(default_factory=list)
    images: list = field(default_factory=list)    # Picture, over the shapes
    normal_color: str = None   # the buttons' shapes while not selected (None: not shown)
    fade_in: float = 0.0       # seconds of fade from black when the menu starts (played once)
    fade_out: float = 0.0      # seconds of fade to black (and silence) at the end of its length
    highlight_width: int = 3   # pixels: the frames' and underlines' thickness (DECISIONS §181)
    themed_width: bool = False  # the width is the theme's, not this menu's own: taken as far as it fits (§191)
    buttons_at_loop: bool = False  # buttons only from the loop point on (the intro plays out)
    loop_pgc: int = 0          # menu PGC with the buttons (number + 1 when the intro is apart)
    prohibit: list = field(default_factory=list)   # remote keys the menu does not allow (uops.NAMES)
    button_offset: int = 0     # number keys: button n is selected with n + this
    pages: int = 1             # pages of the menu as written (each page is a Menu of its own)
    page_of: str = None        # a page: the id of the menu it is a page of
    page: int = 0              # ... and which page (1-based)
    still: bool = False        # DVD: hold the picture, buttons live, instead of looping (§213)
    return_to: str = None      # DVD: the menu the remote's Return key goes to (§213)
    even_frames: bool = False  # a chapter menu: its label frames as high as the page's tallest (§229)
    popup_shows: str = "buttons"  # Blu-ray pop-up: "buttons", or "all" (texts, pictures, shapes too; §248)


@dataclass
class Project:
    path: str
    base_dir: str
    disc: Disc
    titles: list
    menus: list
    warnings: list = field(default_factory=list)
    playlists: list = field(default_factory=list)
    scripts: dict = field(default_factory=dict)    # {id: navscript statements}
    files = ()      # (no field: every file it names, by its full path, which no output may replace; §517)

    def title(self, tid):
        return next((t for t in self.titles if t.id == tid), None)

    def playlist(self, pid):
        return next((p for p in self.playlists if p.id == pid), None)

    @property
    def uses_playlists(self):
        return bool(self.playlists)

    def titleset_titles(self, n):
        return sorted((t for t in self.titles if t.titleset == n), key=lambda t: t.number)

    @property
    def titleset_count(self):
        return max(t.titleset for t in self.titles)

    def disc_for(self, title):
        """The disc settings with this title's aspect ratio (for encoding)."""
        return dataclasses.replace(self.disc, aspect=title.aspect)

    def menu(self, mid):
        return next((m for m in self.menus if m.id == mid), None)

    @property
    def root_menu(self):
        return self.menus[0] if self.menus else None

    @property
    def uses_remote_menu(self):
        return any(t.remote_menu for t in self.titles)

    @property
    def uses_playall(self):
        return "playall" in self.actions()

    @property
    def overrides(self):
        """End-action overrides used by buttons, in a fixed order (1-based
        numbers in the override register)."""
        return sorted({b.override for m in self.menus for b in m.buttons if b.override})

    @property
    def link_effects(self):
        """[(menu, button)] of the buttons whose link transition oncemore
        makes (transition_effect) and has not made yet (§246)."""
        return [(m, b) for m in self.menus for b in m.buttons
                if b.transition_effect and not b.transition]

    @property
    def link_transitions(self):
        """The link transitions the disc plays: one per (transition video,
        action, override, audio, subtitle) of a button, in menu and button
        order (see transition_key)."""
        out = []
        for m in self.menus:
            for b in m.buttons:
                if b.transition and transition_key(b) not in out:
                    out.append(transition_key(b))
        return out

    @property
    def uses_last_menu(self):
        """Some title / playlist end action or override returns to the last menu."""
        ends = [t.end_action for t in self.titles] + [p.end_action for p in self.playlists] + \
            [b.override for m in self.menus for b in m.buttons if b.override] + \
            [b.action for t in self.titles for b in t.buttons]
        ends = [x for a in ends for x in self.plays(a)]
        return "lastmenu" in ends and bool(self.menus)

    def plays(self, action):
        """The actions `action` plays: those of its script (commands:<id>),
        else itself."""
        if action and action.startswith("commands:") and action[9:] in self.scripts:
            return navscript.actions(self.scripts[action[9:]])
        return [action]

    def actions(self, scripts=True):
        """Every action of the disc: first play, Title key, buttons and their
        overrides, menu, title and playlist end actions, buttons over titles;
        a script's (commands:<id>) as the actions it plays, or, without
        `scripts`, as itself."""
        out = [self.disc.first_play, self.disc.title_key]
        for m in self.menus:
            out += [b.action for b in m.buttons] + [b.override for b in m.buttons]
            if m.loop is not None:
                out.append(m.end_action)
        out += [t.end_action for t in self.titles] + [p.end_action for p in self.playlists]
        out += [b.action for t in self.titles for b in t.buttons]
        return [x for a in out if a for x in (self.plays(a) if scripts else [a])]

    @property
    def entry_buttons(self):
        """{menu id: {button ids}} that links open with that button highlighted."""
        out = {}
        for a in self.actions():
            kind, mid, button = parse_action(a)
            if kind == "menu" and button:
                out.setdefault(mid, set()).add(button)
        return out

    @property
    def uses_resume(self):
        return any(b.action == "resume" for m in self.menus for b in m.buttons)

    def playall_next(self, title):
        """Title after `title` in "Play all" order (project order), or None."""
        i = self.titles.index(title)
        return self.titles[i + 1] if i + 1 < len(self.titles) else None

    @property
    def audio_langs(self):
        """Language of each audio stream index across the titleset."""
        return _stream_langs([t.audio_tracks for t in self.titles])

    @property
    def subtitle_langs(self):
        return _stream_langs([t.subtitles for t in self.titles])

    @property
    def forced_streams(self):
        """0-based subtitle streams that hold forced subtitles in every title
        that has them (a titleset's titles share one set of attributes, so
        a DVD marks a stream "forced" only then; §241)."""
        n = max((len(t.subtitles) for t in self.titles), default=0)
        return {j for j in range(n)
                if all(t.subtitles[j].forced for t in self.titles if j < len(t.subtitles))}


def _stream_langs(per_title):
    out = []
    for tracks in per_title:
        for i, tr in enumerate(tracks):
            if i >= len(out):
                out.append(tr.lang)
            elif out[i] is None:
                out[i] = tr.lang
    return out


# --------------------------------------------------------------------------
# loading
# --------------------------------------------------------------------------

def load_schema():
    return json.loads(resources.files("oncemore").joinpath("project.schema.json")
                      .read_text(encoding="utf-8"))


# How many of each a project may have, where the schema says it (maxItems),
# by the name the app uses: its Add buttons stop there and say so (§254), so
# the app, the check and the build give one number.
LIMIT_PATHS = {
    "titles": ("properties", "titles"), "menus": ("properties", "menus"),
    "playlists": ("properties", "playlists"),
    "audio_tracks": ("$defs", "title", "properties", "audio_tracks"),
    "subtitles": ("$defs", "title", "properties", "subtitles"),
    "angles": ("$defs", "title", "properties", "angles"),
    "chapters": ("$defs", "title", "properties", "chapters"),
    "title_buttons": ("$defs", "title", "properties", "buttons"),
    "menu_buttons": ("$defs", "menu", "properties", "buttons"),
}


def input_limits(schema=None):
    """{"dvd": {name: n}, "bluray": {name: n}}: the most of each a project
    may have, from the schema's maxItems (one source for the app's Add
    buttons and the check). A limit of one format only goes in its dict."""
    schema = schema or load_schema()
    out = {}
    for name, path in LIMIT_PATHS.items():
        node = schema
        for k in path:
            node = node[k]
        out[name] = node["maxItems"]
    dvd, bd = dict(out), dict(out)
    if "audio_tracks" in out:
        # the schema allows a Blu-ray's 32; a DVD keeps 8 (audio_track_limit, §252)
        dvd["audio_tracks"] = min(out["audio_tracks"], audio_track_limit("dvd"))
        bd["audio_tracks"] = min(out["audio_tracks"], audio_track_limit("bluray"))
    if "angles" in out:
        # the schema allows a Blu-ray's 254; a DVD keeps 8 (angle_limit, §404)
        dvd["angles"] = min(out["angles"], angle_limit("dvd"))
        bd["angles"] = min(out["angles"], angle_limit("bluray"))
    # (the schema allows a Blu-ray's 999 titles and chapters; a DVD keeps 99: §358)
    for name, limit in (("titles", title_limit), ("chapters", chapter_limit)):
        if name in out:
            dvd[name] = min(out[name], limit("dvd"))
            bd[name] = min(out[name], limit("bluray"))
    return {"dvd": dvd, "bluray": bd}


def resolve_project_path(path):
    if os.path.isdir(path):
        path = os.path.join(path, PROJECT_FILENAME)
    return os.path.abspath(path)


def read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:       # (the mark some editors begin a file with; §517)
            data, long = schemalite.loads(f.read())
    except FileNotFoundError:
        raise ProjectError(f"Project file not found: {path}", code="project_not_found",
                           params={"file": path})
    except json.JSONDecodeError as e:
        raise ProjectError(f"{path}: invalid JSON at line {e.lineno} column {e.colno}: {e.msg}",
                           code="bad_json", params={"line": e.lineno, "column": e.colno})
    except RecursionError:
        raise ProjectError(f"{path}: invalid JSON: nested too deeply", code="bad_json",
                           params={"line": 1, "column": 1}) from None
    except UnicodeDecodeError:
        # (a project file is JSON, which is UTF-8: one saved in another
        # encoding, or not text at all, is said, not a traceback; §401)
        raise ProjectError(f"{path}: not UTF-8 text; a project file is JSON written in UTF-8",
                           code="project_not_utf8", params={"file": path}) from None
    except OSError as e:
        # (a folder in its place, or a file this user may not read; §401)
        raise ProjectError(f"{path}: cannot be read: {e.strerror or e}",
                           code="project_unreadable", params={"file": path}) from None
    if long:
        # (an integer of more digits than Python reads: the field is named,
        # as the schema's checks name one too large; §397)
        raise ProjectError(f"{path}: does not match the project schema",
                           [{"path": p, "message": m} for p, m in long], code="schema_invalid")
    return data


def load_project(path, check_files=True, slots=False, fmt=None):
    """Load and validate a project. Raises ProjectError listing all issues.
    `fmt`: the format it is built as when not its own disc.format (the
    command's --format), whose limits it is checked against (§358)."""
    path = resolve_project_path(path)
    data = read_json(path)
    return build_project(data, path, check_files=check_files, slots=slots, fmt=fmt)



_LABEL_FONTS = {}


# the page number after a chapter menu's heading, on a title with more than one page
PAGE_FORMAT = "  ({p}/{pages})"


def _page_format_ok(fmt):
    """auto_chapter_menu.page_format: text with {p} and {pages} (a format
    spec such as {p:02d} too), and no other field."""
    import string
    try:
        fields = [f for _, f, _, _ in string.Formatter().parse(fmt) if f is not None]
        if any(f not in ("p", "pages") for f in fields):
            return False
        fmt.format(p=1, pages=2)
    except (ValueError, KeyError, IndexError, TypeError):
        return False
    return True


_BREAKS = re.compile(r"\r\n|[\n\r\t\v\f\x1c-\x1e\x85\u2028\u2029]")


def page_spec(spec, p):
    """A chapter menu's settings for page `p` (from 0): its own over the
    menu's (auto_chapter_menu.pages; §471). A page with a picture of its own
    does not take the menu's video, which would cover it."""
    pages = spec.get("pages") or []
    own = (pages[p] if p < len(pages) else None) or {}
    out = {k: v for k, v in spec.items() if k != "pages"}
    if own.get("background") and "background_video" not in own:
        out.pop("background_video", None)
    out.update(own)
    return out


def whole(text):
    """The text with a letter and its marks as one character: a file's name
    from a Mac may have "が" as "か" and a mark, and few fonts have the mark
    alone (DECISIONS §546). Nothing else is changed: NFC of the whole text
    would also give a kanji of a person's name (U+FA1B) its other form."""
    if not isinstance(text, str) or text.isascii() or unicodedata.is_normalized("NFC", text):
        return text
    parts = []
    for c in text:
        if parts and (unicodedata.combining(c) or 0x1160 <= ord(c) <= 0x11FF):
            parts[-1] += c
        else:
            parts.append(c)
    return "".join(unicodedata.normalize("NFC", x) if len(x) > 1 else x for x in parts)


def one_line(text):
    """A name as one line: a line break or tab in it a space, and the spaces
    at its ends left out. Names (a title's, a chapter's, a button's label,
    a chapter menu's heading) are drawn as one line; only a menu's texts
    are paragraphs (DECISIONS §355)."""
    if not isinstance(text, str):
        return text
    return whole(_BREAKS.sub(" ", text).strip())


def _picture_label(text):
    """The label of a button with a thumbnail: one line, or two where a
    chapter menu made an ordinary one wrapped it under its picture (§368).
    Each line is one_line's, empty lines are left out, and a third line
    and more join the second, as two lines are all a chapter menu wraps to."""
    if not isinstance(text, str):
        return text
    lines = [x for x in (one_line(x) for x in re.split(r"\r\n|[\n\r\u2028\u2029]", text)) if x]
    return "\n".join(lines[:1] + [" ".join(lines[1:])] if len(lines) > 1 else lines)


def _label_width(text, size, disc):
    """The width (the menu's own grid) of `text` at `size` in the menu font,
    as _fit_label measures it."""
    from . import menu
    from .silencechapters import _width
    return _width(text, size, disc.width / menu.display_width(disc), _label_font(disc))


def _label_font(disc):
    """The menu font the generated labels are measured with (None: none read)."""
    from . import fontfaces, menu
    from .errors import OncemoreError
    if hasattr(disc, "label_font"):           # (read by the caller; silencechapters.relabel_pictures)
        return disc.label_font
    # (the font that draws them: a sign the first font lacks makes the menus use another, a wider one, and labels
    # measured with the first ran into each other; §517)
    key = disc.font or ("", disc.words)
    if key not in _LABEL_FONTS:
        for words in ("",) if disc.font else (disc.words, ""):
            try:
                _LABEL_FONTS[key] = fontfaces.font(menu.find_font(disc.font, words))
                break
            except (OncemoreError, OSError, fontfaces.FontError):
                _LABEL_FONTS[key] = None
    return _LABEL_FONTS[key]


def _drawn(data):
    """The characters of the words a project's menus may draw, sorted: its names, labels and texts, but for those with
    a font of their own."""
    out = set()

    def walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                if not isinstance(x, str):
                    walk(x)
                elif k in ("name", "label", "text", "heading") and not v.get("font"):
                    out.update(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(data)
    return "".join(sorted(out))


def _fit_label(text, width, size, disc):
    """`text` cut with "..." to `width` (the menu's own grid) at `size`, as
    the menu font draws it (a chapter's name under its picture, which ran
    into the next column's)."""
    from . import menu
    from .silencechapters import _fit
    return _fit(text, width, size, disc.width / menu.display_width(disc), _label_font(disc))


def _fit_apart(texts, width, size, disc, lines=1):
    """The labels of one page of a chapter menu: each of `texts` as
    _fit_label cuts it; where that makes two different names the same label
    ("第12回 さくら幼稚園 発表会 ひよ..." for every class), those are cut in
    the middle instead, the end that tells them apart kept ("第12回 さく...
    ひよこ組"). A label that fits, or is cut to a label no other has, is as
    before (DECISIONS §193). `lines`: a label may take that many lines
    (§197)."""
    labels = [_label_lines(t, width, size, disc, lines) for t in texts]
    same = {}
    for i, (t, lab) in enumerate(zip(texts, labels)):
        if lab != t:
            same.setdefault(lab, {}).setdefault(t, []).append(i)
    for group in same.values():
        if len(group) < 2:
            continue
        full = list(group)
        # where the names part: the words from there on are the end kept
        # (back to the start of the word, when that is near)
        at = min(len(os.path.commonprefix(full)), min(len(t) for t in full) - 1)
        space = max(full[0].rfind(c, 0, at) for c in " \u3000")
        if space >= 0 and at - space <= 8:
            at = space + 1
        made = []
        for t in full:
            start = max(0, min(at, len(t) - 1))
            lab = _cut_middle(t, start, width, size, disc, lines=lines)
            if lab is None:
                # (an end too long for the label loses its own start, not
                # its end; a few characters of the name's start stay)
                lab = next((x for keep in (min(4, start), 1)
                            for x in (_cut_middle(t, i, width, size, disc, keep, lines)
                                      for i in range(start + 1, len(t))) if x), None)
            made.append(lab)
        if None not in made and len(set(made)) > 1:
            for t, lab in zip(full, made):
                for i in group[t]:
                    labels[i] = lab
    return labels


def _ends(text, room, size, disc):
    """`text` as its first characters wider than `room` at `size` and its
    last ones as wide: what a label can show of it, start or end. A text of
    120 characters or fewer (the most a chapter's name was before §310) is
    as it is."""
    if len(text) <= 120:
        return text
    from .silencechapters import _cut_to
    head = _cut_to(text, room, size, disc.width / _display_width(disc), _label_font(disc))
    tail = _cut_to(text[::-1], room, size, disc.width / _display_width(disc),
                   _label_font(disc))[::-1]
    return text if len(head) + len(tail) >= len(text) else head + tail


def _display_width(disc):
    from . import menu
    return menu.display_width(disc)


def _cut_middle(text, at, width, size, disc, keep=1, lines=1):
    """`text` as its start, "..." and its end from `at`, in `width`: the
    most of the start that fits (at least `keep` characters), or None when
    the end is too long for that."""
    tail = text[at:].strip()
    head = text[:at].rstrip()
    font = _label_font(disc) if lines <= 1 else None
    if font is not None and tail:
        # (each head the loop below would try, measured in one pass:
        # DECISIONS §354)
        from . import menu
        squeeze = disc.width / menu.display_width(disc)
        widths = font.cut_widths(head, size, "..." + tail)
        k = len(head)
        while k and (head[k - 1].isspace() or widths[k] * squeeze > width):
            k -= 1
        head = head[:k]
        return f"{head}...{tail}" if len(head) >= max(1, keep) else None
    head = _longest(head, lambda x: _fits_lines(f"{x}...{tail}", width, size, disc, lines))
    while head and not _fits_lines(f"{head}...{tail}", width, size, disc, lines):
        head = head[:-1].rstrip()
    return f"{head}...{tail}" if len(head) >= max(1, keep) and tail else None


# a generated menu's buttons reach this far past their letters and pictures
# (a frame 4 out and the button's area 6 more, menu.MenuBuilder.layout; and
# 2 for a label drawn a pixel or two wider than it is measured)
BUTTON_PAD = 12


def safe_margin(width):
    """The left and right margin of a generated chapter menu: the
    title-safe area (10 % in) and a button's reach (DECISIONS §197)."""
    return round(width * 0.1) + BUTTON_PAD


def nav_row(height, nav_size, tall=1.45):
    """The y of a chapter menu's BACK / PREV / NEXT row: its buttons end
    at the title-safe area's foot (DECISIONS §197). `tall`: how high its
    letters reach, in sizes (1.45, or the menu font's ascender and
    descender when they reach further)."""
    return round(height * 0.9 - nav_size * max(1.45, tall)) - 8


def heading_y(height):
    """The y of a chapter menu's heading: at the title-safe area's top."""
    return round(height * 0.1)


def chapter_grid(per_page, width, height, margin=None, label_size=22, heading_size=32,
                 nav_size=26, lines=1, line_pitch=None, tall=1.45, labels=True):
    """Where a chapter menu's pictures go: {"cols", "rows", "thumb_w",
    "thumb_h", "xs", "row_y", "label_xs", "label_w"} for `per_page`
    pictures a page on a menu `width` x `height` (storage pixels), or a
    ValueError saying what does not fit. Everything is inside the
    title-safe area (DECISIONS §197): the heading under its top, the
    BACK / PREV / NEXT row above its foot, and the columns between the
    margins (`margin`; None: safe_margin). Each column is a cell as wide
    as the margins and a 24-pixel gap between columns allow: its picture
    in the middle, its label from the picture's left to the cell's right,
    in `lines` lines of `line_pitch` pixels (one: 1.45 sizes). `tall`: how
    high a line's letters reach, in sizes (the menu font's ascender and
    descender; room for 1.45 at least), for the labels and the BACK row
    alike, so a font that reaches further keeps them apart. "left": where
    the heading and BACK start, the first picture's left (the margin with
    one column), so the page lines up. `labels` False: no labels under the
    pictures, which take their room (DECISIONS §389)."""
    k = height / 480
    if margin is None:
        margin = safe_margin(width)
    cols, rows = CHAPTER_GRIDS[per_page]
    # (a heading taller than 32 pushes the pictures down)
    top = heading_y(480) + 42 + max(0, heading_size - 32) * 1.3 / k
    bottom = nav_row(height, nav_size, tall) / k + 4
    pitch = (bottom - top) / rows
    # under a picture: 8 px, its label and a gap, so a label stays clear of
    # the next row's frame (and of the BACK / PREV / NEXT row)
    area = 56 * k + max(0, label_size - 22) * 1.25 \
        + max(0, math.ceil(label_size * tall) - math.ceil(label_size * 1.45))
    if not labels:
        # (no label: under a picture only the room that keeps its frame and
        # its button's area clear of the next row's and of BACK; §389)
        area = 24 * k
    elif lines > 1:
        # (each line more as far down as drawtext sets it: the font's
        # line height, its line gap included)
        area += (lines - 1) * max(line_pitch or 0, math.ceil(label_size * 1.45))
    cell = (width - 2 * margin - (cols - 1) * 24) // cols
    wide = min(width // (cols + 1), cell)
    thumb_h = min(wide * height // width, math.floor(pitch * k - area + 1e-9))
    thumb_w = wide if thumb_h == wide * height // width else thumb_h * width // height
    # (a picture under a twelfth of the screen's height is too small to tell)
    if thumb_h < 40 * k or cell < 1:
        if not labels:
            raise ValueError(f"{per_page} chapters a page do not fit with a heading of "
                             f"{heading_size} and a margin of {margin}")
        raise ValueError(f"{per_page} chapters a page do not fit with labels of {label_size}, "
                         f"a heading of {heading_size} and a margin of {margin}")
    if cols > 1:
        gap = (width - 2 * margin - cols * cell) // (cols - 1)
        cells = [margin + c * (cell + gap) for c in range(cols)]
        xs = [x + (cell - thumb_w) // 2 for x in cells]
        label_w = cell - (cell - thumb_w) // 2
    else:
        xs = [(width - thumb_w) // 2]
        label_w = width - margin - xs[0]
    row_y = [round((top + r * pitch) * k) for r in range(rows)]
    return {"cols": cols, "rows": rows, "thumb_w": thumb_w, "thumb_h": thumb_h, "xs": xs,
            "row_y": row_y, "label_xs": list(xs), "label_w": label_w,
            "left": xs[0] if cols > 1 else margin}


def _label_lines(text, width, size, disc, lines=1):
    """`text` as a label of at most `lines` lines `width` wide (the menu's
    own grid): broken where typeset.wrap breaks it, the last line cut with
    "..." when it is too long (DECISIONS §197)."""
    if lines <= 1:
        return _fit_label(text, width, size, disc)
    from .silencechapters import ellipsized, right_to_left
    if _fits_lines(text, width, size, disc, lines):
        return text
    rows = text.split("\n")
    if len(rows) == lines:
        # (broken where a person broke it: each line cut on its own; §455)
        return "\n".join(_fit_label(x, width, size, disc) for x in rows)
    rtl = right_to_left(text)
    text = _longest(text, lambda x: _fits_lines(("..." + x) if rtl else (x + "..."),
                                                width, size, disc, lines))
    k = len(text)
    while k and not _fits_lines(("..." + text[:k]) if rtl else (text[:k] + "..."),
                                width, size, disc, lines):
        k -= 1
    return ellipsized(text, k)


def _longest(text, fits):
    """Past 120 characters (a name of any length, §310): `text` cut, by
    halves, to one character more than the longest start that `fits`, for
    the cut a character at a time that follows; shorter, as it is."""
    if len(text) <= 120:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if fits(text[:mid]):
            lo = mid
        else:
            hi = mid - 1
    return text[:lo + 1]


def _wrap_label(text, width, size, disc):
    from . import typeset
    def measure(x):
        return _label_width(x, size, disc)
    return _whole_bracket(typeset.wrap(text, measure, width), text, measure, width)


_BRACKETS = {"『": "』", "「": "」", "（": "）", "(": ")", "【": "】", "〈": "〉", "《": "》",
             "［": "］", "[": "]", "〔": "〕", "“": "”"}


def _whole_bracket(wrapped, text, measure, width):
    """A label on two lines whose break falls inside brackets: broken before
    the bracket when what is from it on fits the second line, so a name's
    title stays whole (DECISIONS §447)."""
    rows = wrapped.split("\n")
    if len(rows) != 2 or "\n" in text:
        return wrapped
    first = rows[0]
    for i, ch in enumerate(first):
        if ch in _BRACKETS and _BRACKETS[ch] not in first[i:]:
            head = first[:i].rstrip(" ")
            if head and first[:i] == text[:i] and measure(text[i:]) <= width:
                return head + "\n" + text[i:]
            break
    return wrapped


def _fits_lines(text, width, size, disc, lines):
    if lines <= 1:
        return _label_width(text, size, disc) <= width
    return len(_wrap_label(text, width, size, disc).split("\n")) <= lines


# (the widest a field of a label may be padded or cut to: a menu is 1920
# pixels wide at most (a Blu-ray's), and a character takes a pixel at least,
# so a label of more characters could never be shown whole; a nested width
# such as {n:{n}{n}} asks for millions of characters; DECISIONS §399)
LABEL_FIELD_MAX = 1920


class LabelFormatError(Exception):
    """A label format that reaches into its value ({n.real}, {n[0]}), or
    whose format spec does not suit it or is wider than a label (§399)."""


def _label_formatter(values):
    import string

    class Fill(string.Formatter):
        def get_field(self, name, args, kwargs):
            root = re.match(r"[^.\[]*", name).group()
            if root in values and root != name:
                raise LabelFormatError(f"{{{name}}} reaches into {{{root}}}: write {{{root}}} "
                                       f"itself (a format spec such as {{{root}:02d}} "
                                       "is fine)")
            return super().get_field(name, args, kwargs)

        def format_field(self, value, spec):
            big = [d for d in re.findall(r"\d+", spec)
                   if len(d.lstrip("0")) > 6 or int(d) > LABEL_FIELD_MAX]
            if big:
                raise LabelFormatError(f"the format spec {spec!r} asks for {big[0]} "
                                       f"characters; a label can show {LABEL_FIELD_MAX} at most")
            try:
                return format(value, spec)
            except (ValueError, TypeError, OverflowError) as e:
                raise LabelFormatError(f"the format spec {spec!r} does not suit "
                                       f"{value!r} ({e})") from None

        def convert_field(self, value, conversion):
            try:
                return super().convert_field(value, conversion)
            except ValueError as e:
                raise LabelFormatError(f"!{conversion} is not a conversion ({e}); "
                                       "use !r, !s or !a, or none") from None
    return Fill()


def fill_label(fmt, **values):
    """A label format filled in with `values` (the chapter number n, and a
    name): each field is one of them, as it is ({n}, {n!r}) or with an
    ordinary format spec ({n:02d}, {n:>3}). A field that reaches into a
    value ({n.real}, {n[0]}), a spec that does not suit the value ({n:q}) or
    one that is wider or longer than any label could show raise
    LabelFormatError; a field of another name raises KeyError, {} IndexError
    and broken braces ValueError, as str.format does (§399)."""
    import string
    # (any field that reaches into a value is refused before anything is
    # filled in, wherever it is, a nested spec too)
    def walk(s, depth):
        for _, name, spec, _ in string.Formatter().parse(s):
            if name is None:
                continue
            root = re.match(r"[^.\[]*", name).group()
            if root in values and root != name:
                _label_formatter(values).get_field(name, (), values)
            if spec and depth < 2:
                walk(spec, depth + 1)
    walk(fmt, 0)
    return _label_formatter(values).vformat(fmt, (), values)


def _chapter_label(fmt, n):
    """auto_chapter_menu.label_format with the chapter number: {n} (with a
    format spec such as {n:02d}); other braces are kept as written. A field
    of n that reaches into it or a spec that does not suit it raises
    LabelFormatError (§399)."""
    try:
        return fill_label(fmt, n=n)
    except (KeyError, IndexError, ValueError):
        return fmt.replace("{n}", str(n))


def build_project(data, path, check_files=True, slots=False, fmt=None):
    """`slots`: a title with no recording yet (a project from a project
    template) is a warning even where files are checked: for what needs the
    menus' files but no title (a menu's preview, §191). `fmt`: the format
    it is built as ("dvd", "bluray", "avchd", "web", "mp4"; None: its own
    disc.format), whose limits on titles, chapters and sound tracks apply
    (§358)."""
    base = os.path.dirname(os.path.abspath(path))
    issues = [{"path": p, "message": m} for p, m in schemalite.validate(data, load_schema())]
    if issues:
        raise ProjectError(f"{path}: does not match the project schema", issues,
                           code="schema_invalid")
    # (what 2.0 added is made by the Rust engine alone; this one is what 1.6 was: §491)
    late = schemalite.newer(data, load_schema())
    if late:
        raise ProjectError(f"{path}: made with a newer oncemore",
                           [{"path": p, "message": f"this needs oncemore {v}; this is the 1.6 engine"} for p, v in late],
                           code="needs_2_0")
    b = _Builder(data, path, base, check_files, slots)
    b.fmt = fmt
    project = b.build()
    if b.issues:
        raise ProjectError(f"{path}: invalid project", b.issues, code="project_invalid")
    return project


class _Builder:
    def __init__(self, data, path, base, check_files, slots=False):
        self.slots = slots
        self.fmt = None
        self.data = data
        self.path = path
        self.base = base
        self.check_files = check_files
        self.issues = []
        self.warnings = []
        self.files = []

    def prohibit(self, where, obj):
        """A title's or a menu's prohibited remote keys (uops.NAMES), in that order."""
        from .uops import NAMES
        names = obj.get("prohibit") or []
        for n in names:
            if n not in NAMES:
                self.err(f"{where}.prohibit", f"{n!r} is not a remote key oncemore can turn off "
                                              f"({', '.join(NAMES)})")
        return [n for n in NAMES if n in names]

    def built_as(self):
        """The format whose limits apply: the one it is built as (the
        command's --format), else disc.format. The web version and an MP4
        are checked as the project's own disc (§358)."""
        if self.fmt in ("dvd", "bluray", "avchd"):
            return self.fmt
        return self.data.get("disc", {}).get("format", "dvd")

    def bitrate(self, where, value, instead=None):
        """parse_bitrate, with a string of more digits than a float holds
        said as a problem of `where` (`instead` in its place, so the rest is
        still checked; §397)."""
        try:
            return parse_bitrate(value)
        except ValueError as e:
            self.err(where, str(e))
            return instead

    def err(self, where, msg, code=None, **params):
        # (said once: a disc setting that every chapter menu, or every page
        # of one, takes is one problem; §376)
        if not any(x["path"] == where and x["message"] == msg for x in self.issues):
            self.issues.append(issue(where, msg, code, **params))

    def warn(self, text):
        if text not in self.warnings:
            self.warnings.append(text)

    def file(self, where, rel, kind="file"):
        if rel is None:
            return None
        p = os.path.normpath(os.path.join(self.base, os.path.expanduser(rel)))
        self.files.append(p)
        exists = os.path.exists(p) if kind == "any" else os.path.isfile(p)
        if self.check_files and not exists:
            self.err(where, f"file not found: {rel}", code="file_not_found", file=rel)
        return p

    def shown_links(self, x, hidden, at="", key=""):
        """`x`, the project as written, with a link to a button that is hidden
        (`hidden`: menu:<menu>:<button> of each) taken as one to its menu, and
        that said: the button is not on the disc (§45, §516)."""
        if isinstance(x, dict):
            return {k: self.shown_links(v, hidden, f"{at}.{k}" if at else k, k) for k, v in x.items()}
        if isinstance(x, list):
            return [self.shown_links(v, hidden, f"{at}[{i}]", key) for i, v in enumerate(x)]
        if not isinstance(x, str) or not (key in ("action", "override", "end_action", "back")
                                          or at.startswith("scripts.")):
            return x

        def menu(m):
            if m[0] not in hidden:
                return m[0]
            _, mid, bid = m[0].split(":")
            self.warn(f"{at}: button {bid!r} of menu {mid!r} is hidden, so this opens the menu")
            return f"menu:{mid}"
        return re.sub(r"(?<![A-Za-z0-9_])menu:[A-Za-z0-9_-]+:[A-Za-z0-9_-]+(?![A-Za-z0-9_:-])", menu, x)

    def build(self):
        d = self.data
        hidden = {f"menu:{m['id']}:{b['id']}" for m in d.get("menus", []) for b in m["buttons"]
                  if b.get("hidden")}
        if hidden:
            d = self.shown_links(d, hidden)
        dd = {**d["disc"], "label": whole(d["disc"]["label"])}
        label = normalize_label(dd["label"])
        name = disc_name(dd["label"])
        if label != dd["label"]:
            self.warnings.append(f"disc.label normalised to {label!r}")
        wide = [c for c in dd["label"] if ord(c) > 0xFFFF]
        if name:
            self.warnings.append(f"disc.label {label!r} is the ISO 9660 name and the one players "
                                 f"read; a computer shows {name!r}")
            if wide:
                # (the rest of the name is kept: §361)
                self.warnings.append(f"disc.label: a computer shows {name!r}: it has "
                                     f"{', '.join(map(repr, dict.fromkeys(wide)))}, which a "
                                     "disc's name cannot hold (an emoji, or a rare kanji such "
                                     "as 𠮷), so that is left out")
        elif label != dd["label"] and not dd["label"].isascii():
            wide = next((c for c in dd["label"] if ord(c) > 0xFFFF), None)
            why = (f"it has {wide!r}, which a disc's name cannot hold (an emoji, or a rare "
                   "kanji such as 𠮷)" if wide
                   else "it is more than 32 characters" if len(dd["label"].strip()) > 32
                   else "it has a character that is not printed (a tab, a line break)")
            self.warnings.append(f"disc.label: a computer shows {label!r}, not the label as "
                                 f"written: {why}")
        vb = dd.get("video_bitrate", "auto")
        disc = Disc(
            label=label,
            name=name,
            written=" ".join(dd["label"].split()) or None,
            standard=dd["standard"],
            aspect=dd["aspect"],
            target=dd.get("target", "DVD5"),
            first_play=dd.get("first_play"),
            title_key=dd.get("title_key"),
            rom_files=[self.file(f"disc.rom_files[{j}]", r, kind="any")
                       for j, r in enumerate(dd.get("rom_files", []))],
            font=self.file("disc.font", dd["font"]) if dd.get("font") else None,
            video_bitrate=None if vb == "auto" else self.bitrate("disc.video_bitrate", vb),
            bluray_target=dd.get("bluray", {}).get("target", "BD25"),
            bluray_video=dd.get("bluray", {}).get("video", "1080"),
            bluray_quality=int(dd.get("bluray", {}).get("quality", 19)),
            bluray_hardware=dd.get("bluray", {}).get("hardware_encoder", False) is True,
            bluray_end_black=int(dd.get("bluray", {}).get("end_black", 8)),
            web_height=int(dd.get("web", {}).get("height", 720)),
            web_quality=int(dd.get("web", {}).get("quality", 21)),
            web_audio_bitrate=self.bitrate("disc.web.audio_bitrate",
                                           dd.get("web", {}).get("audio_bitrate", "160k"), 160_000),
            subtitles_off=bool(dd.get("subtitles_off")),
            format=dd.get("format", "dvd"),
            thumbnail_offset=float(dd.get("thumbnail_offset", 1.0)),
            output_folder=dd.get("output_folder"),
            burn_speed=dd.get("burn_speed"),
        )
        disc.words = _drawn(d)
        # the disc's theme: what a menu, a generated one too, and its buttons
        # take when they say nothing (DECISIONS §163)
        self._theme = dict(dd.get("theme") or {})
        # the titles' sound where a title says nothing (DECISIONS §338)
        self._disc_audio = dict(dd.get("audio") or {})
        # the chapter menus' look where a title's says nothing (DECISIONS §338);
        # what names one title's menu is that title's alone
        self._disc_cm = dict(dd.get("chapter_menu") or {})
        for k in CM_OWN_KEYS:
            if k in self._disc_cm:
                self.err(f"disc.chapter_menu.{k}", "is a title's own (give it in the title's "
                                                    "auto_chapter_menu)")
                del self._disc_cm[k]
        lb = dd.get("layer_break", "auto")
        if lb != "auto":
            tid, _, ch = lb.rpartition(":")
            disc.layer_break = (tid, int(ch))
        for j, r in enumerate(disc.rom_files):
            if os.path.basename(r.rstrip(os.sep)).upper() in ("VIDEO_TS", "AUDIO_TS"):
                self.err(f"disc.rom_files[{j}]", "VIDEO_TS / AUDIO_TS are made by oncemore")
        k = STANDARDS[disc.standard][1] / 480
        style = {"size": round(30 * k), "color": "#FFFFFF", "outline": "#000000",
                 "outline_width": 3, "margin": round(36 * k)}
        style.update(dd.get("subtitle_style", {}))
        # (a font of their own, else the disc's; the line pitch and the
        # alignment are only in the style when set, so a style without
        # them draws as before; DECISIONS §183)
        if style.get("font"):
            style["font"] = self.file("disc.subtitle_style.font", style["font"])
        else:
            style.pop("font", None)
        disc.subtitle_style = style
        # (a margin of the frame's height or more puts every line off the
        # picture, where nothing is drawn; DECISIONS §314)
        if style["margin"] >= STANDARDS[disc.standard][1]:
            self.err("disc.subtitle_style.margin", f"must be less than the frame's height "
                     f"({STANDARDS[disc.standard][1]}): the lines would be off the picture",
                     code="subtitle_margin", h=STANDARDS[disc.standard][1])
        if disc.video_bitrate is not None and not 1_000_000 <= disc.video_bitrate <= 8_000_000:
            self.err("disc.video_bitrate", "must be between 1M and 8M", code="video_bitrate_range")
        if not 64_000 <= disc.web_audio_bitrate <= 320_000:
            self.err("disc.web.audio_bitrate", "must be between 64k and 320k",
                     code="web_audio_bitrate_range")

        titles = []
        self._disc = disc
        most = title_limit(self.built_as())
        if len(d["titles"]) > most:
            self.err("titles", f"{len(d['titles'])} titles; {DISC_NAMES[self.built_as()]} "
                               f"has at most {most}"
                     + ("" if self.built_as() == "bluray" else f" (a Blu-ray {BD_TITLES})"),
                     code="too_many_titles", n=len(d["titles"]), max=most)
        for i, t in enumerate(d["titles"]):
            titles.append(self.title(i, t))
        self.unique([t.id for t in titles], "titles")
        self._titles = {t.id: t for t in titles}

        menus = []
        for i, m in enumerate(d.get("menus", [])):
            menus.extend(self.paginate(i, self.menu(i, m, disc), m))
        user_menu_ids = [m.id for m in menus if not m.page_of]

        # first_play / default end actions need to know the menus
        if disc.first_play is None:
            disc.first_play = f"menu:{menus[0].id}" if menus else f"title:{titles[0].id}"
        default_menu = None
        if disc.first_play.startswith("menu:"):
            default_menu = disc.first_play
        elif menus:
            default_menu = f"menu:{menus[0].id}"

        for i, t in enumerate(d["titles"]):
            if "end_action" not in t:
                titles[i].end_action = default_menu or "stop"

        # chapter menus
        for i, t in enumerate(d["titles"]):
            spec = t.get("auto_chapter_menu")
            if spec:
                own = {} if spec is True else spec
                menus.extend(self.chapter_menus(i, titles[i], {**self._disc_cm, **own}, disc,
                                                default_menu, own=set(own)))
        self.unique([m.id for m in menus], "menus")
        for m in menus:
            ends = [x.animate.end for x in list(m.images) + list(m.texts) if x.animate]
            if ends and not m.page_of and not m.still and m.loop_point < max(ends):
                self.warnings.append(
                    f"menu {m.id!r}: what comes in comes in again each time the menu loops; "
                    f"set its loop point to {max(ends):g} s or later to play it once")

        # Menu order: the first-play menu (or first menu) becomes PGC 1, the
        # titleset "root" menu. The rest keep their order.
        if disc.first_play.startswith("menu:"):
            fid = disc.first_play[5:]
            menus.sort(key=lambda m: 0 if m.id == fid else 1)
        # (a menu whose buttons wait for its loop point is two PGCs: the intro,
        # then the buttons)
        n = 1
        for m in menus:
            m.number = n
            m.loop_pgc = n + 1 if m.buttons_at_loop else n
            n = m.loop_pgc + 1
        # DVD keeps one video/audio format per titleset: group titles by
        # (aspect, audio codec, channels); the first title's group is
        # titleset 1, which also holds the menus. Buttons over a title are
        # its first subpicture stream, which a subtitled title of the same
        # titleset would describe as its subtitles: a title with buttons
        # and a subtitled one go to different titlesets (§135).
        groups = []                      # [format, has buttons, has subtitles]
        for t in titles:
            t.aspect = t.aspect or disc.aspect
            key = (t.aspect, t.audio_codec, t.audio_channels)
            for n, g in enumerate(groups):
                if g[0] == key and not (t.buttons and g[2]) and not (t.subtitles and g[1]):
                    break
            else:
                n, g = len(groups), [key, False, False]
                groups.append(g)
            g[1] = g[1] or bool(t.buttons)
            g[2] = g[2] or bool(t.subtitles)
            t.titleset = n + 1
        offset = 0
        for ts in range(1, len(groups) + 1):
            members = [t for t in titles if t.titleset == ts]
            for n, t in enumerate(members, 1):
                t.number = n
                t.global_number = offset + n
            offset += len(members)

        playlists = [self.playlist(i, pl) for i, pl in enumerate(d.get("playlists", []))]
        self.unique([pl.id for pl in playlists], "playlists")
        project = Project(self.path, self.base, disc, titles, menus, self.warnings, playlists)
        project.files = self.files
        for sid, text in d.get("scripts", {}).items():
            try:
                project.scripts[sid] = navscript.parse(text)
            except navscript.ScriptError as e:
                self.err(f"scripts.{sid}", str(e))
        resolve_pages(project)
        self.check_refs(project, user_menu_ids)
        return project

    def paginate(self, i, menu, m):
        """A menu with pages as one Menu per page: page 1 keeps the menu's id,
        page n is <id>~n. Each holds the objects of its page and those of
        every page; page:next / page:prev / page:<n> become links to the
        page (next from the last page goes to the first, prev from the first
        to the last)."""
        if menu.pages == 1:
            return [menu]
        where = f"menus[{i}]"
        out = []
        for n in range(1, menu.pages + 1):
            def on(items):
                return [x for x in items if x.page in (0, n)]
            buttons = []
            for b in on(menu.buttons):
                kind, target, _ = parse_action(b.action)
                if kind == "page":
                    to = {"next": n % menu.pages + 1,
                          "prev": (n - 2) % menu.pages + 1}.get(target) or int(target)
                    if to > menu.pages:
                        self.err(f"{where}.buttons[{menu.buttons.index(b)}].action",
                                 f"the menu has {menu.pages} pages")
                        to = 1
                    b = dataclasses.replace(b, action=f"menu:{page_id(menu.id, to)}")
                buttons.append(b)
            if not buttons:
                self.err(f"{where}.pages", f"page {n} has no buttons", code="page_no_buttons", n=n)
            ids = {b.id for b in buttons}
            out.append(dataclasses.replace(
                menu, id=page_id(menu.id, n), page_of=menu.id, page=n, buttons=buttons,
                **self.page_look(f"{where}.page_looks[{n - 1}]", menu, m, n),
                texts=on(menu.texts), shapes=on(menu.shapes), images=on(menu.images),
                default_button=menu.default_button if menu.default_button in ids else None))
        return out

    def page_look(self, where, menu, m, n):
        """What page `n` of a menu has of its own (page_looks; §471): its
        background, the video behind it, its colour and its music. A crop or
        a brightness set for the menu's background is not for another one."""
        looks = m.get("page_looks") or []
        own = (looks[n - 1] if n <= len(looks) else None) or {}
        if not own:
            return {}
        spec = page_spec({**{k: v for k, v in m.items() if k != "page_looks"}, "pages": looks}, n - 1)
        out = {k: self.file(f"{where}.{k}", own[k]) for k in ("background", "background_video", "audio") if k in own}
        if "background" in own or "background_video" in own:
            out["background_adjust"] = None
            if not spec.get("background_video"):
                out["background_video"] = None
        if "background_color" in own:
            out["background_color"] = own["background_color"]
        return {**out, "duration": self.themed_duration(spec)}

    def unique(self, ids, where):
        seen = set()
        for i in ids:
            if i in seen:
                self.err(where, f"duplicate id {i!r}", code="duplicate_id", id=i)
            seen.add(i)

    def trimmed(self, where, t):
        """A title kept from `in` to `out` of its recording (DECISIONS §205):
        built as a title of one clip, so only the kept part is read and
        encoded and nothing else is made for it. The title's own times
        (chapters and their posters, its buttons, subtitles and captions)
        stay the recording's: they are moved to the kept part here, and what
        is outside it is dropped with a warning. Returns the title's JSON as
        the rest of title() reads it."""
        plain = {k: v for k, v in t.items() if k not in ("in", "out")}
        try:
            a = parse_time(t.get("in", 0))
            b = parse_time(t["out"]) if t.get("out") is not None else None
        except ValueError as e:
            self.err(f"{where}.in", str(e))
            return plain
        if b is not None and b <= a:
            self.err(f"{where}.out", "must be after in", code="out_before_in")
            return plain
        if "source" not in t:
            if "clips" in t or "slideshow" in t:
                self.err(f"{where}.in", "in and out are for a title from one recording; a clip "
                                        "has its own in and out", code="trim_not_with",
                         key="clips" if "clips" in t else "slideshow")
            return plain                       # (an empty slot: nothing to trim yet)
        audio = t.get("audio") or {}
        clash = [k for k, bad in (("audio_tracks", "audio_tracks" in t), ("angles", "angles" in t),
                                  ("transcode", t.get("transcode") is False),
                                  ("audio.passthrough", bool(audio.get("passthrough"))
                                   or audio.get("codec") == "dts"),
                                  ("picture", "picture" in t)) if bad]
        if is_image(t["source"]):
            clash.insert(0, "source")
        for k in clash:
            self.err(f"{where}.{k}", f"a title trimmed with in and out is encoded from its one "
                                     f"recording's picture and sound, so it cannot have {k}",
                     code="trim_not_with", key=k)
        if clash:
            return plain
        eps = 1e-6
        inside = lambda x: x >= a - eps and (b is None or x < b - eps)     # noqa: E731
        out = dict(plain)
        if "chapters" in t:
            parsed, bad = [], []
            for c in t["chapters"]:
                spec = dict(c) if isinstance(c, dict) else {"time": c}
                try:
                    at = parse_time(spec["time"])
                    poster = parse_time(spec["poster"]) if "poster" in spec else None
                except (ValueError, KeyError):
                    bad.append(c)              # (title() says what is wrong with it)
                    continue
                parsed.append((at, spec, poster))
            parsed.sort(key=lambda x: x[0])
            before = [x for x in parsed if x[0] < a - eps]
            # the chapter playing at `in` starts the kept part, with its name,
            # unless one starts right there; the ones before it are gone
            starts = not any(abs(x[0] - a) <= eps for x in parsed)
            carried = before[-1] if before and starts else None
            dropped = [x[0] for x in before if x is not carried and x[0] > eps or
                       x is not carried and x[1].get("name")]
            dropped += [x[0] for x in parsed if b is not None and x[0] >= b - eps]
            kept = []
            for at, spec, poster in ([(a, carried[1], carried[2])] if carried else []) + \
                    [x for x in parsed if inside(x[0])]:
                spec = dict(spec, time=round(at - a, 6))
                spec.pop("poster", None)
                if poster is not None and inside(poster):
                    spec["poster"] = round(poster - a, 6)
                kept.append(spec)
            if dropped:
                self.warnings.append(
                    f"{where}.chapters: {len(dropped)} chapter(s) outside the kept part "
                    f"({format_time(a)} to {format_time(b) if b is not None else 'the end'}) "
                    "are dropped: " + ", ".join(format_time(x) for x in dropped))
            out["chapters"] = (kept + bad) or [0]
        if "buttons" in t:
            kept = []
            for bt in t["buttons"]:
                try:
                    s = parse_time(bt["start"])
                    e = parse_time(bt["end"]) if bt.get("end") is not None else None
                except (ValueError, KeyError):
                    kept.append(bt)
                    continue
                if (b is not None and s >= b - eps) or (e is not None and e <= a + eps):
                    self.warnings.append(f"{where}.buttons: {bt.get('id')!r} is outside the "
                                         "kept part and is dropped")
                    continue
                bt = dict(bt, start=round(max(0.0, s - a), 6))
                if e is None or (b is not None and e >= b - eps):
                    bt.pop("end", None)
                else:
                    bt["end"] = round(e - a, 6)
                kept.append(bt)
            out["buttons"] = kept
        if a and t.get("subtitles"):
            out["subtitles"] = [dict(s, offset=self.subtitle_offset(
                f"{where}.subtitles[{j}].offset", s.get("offset", 0)) + a)
                for j, s in enumerate(t["subtitles"])]
        if a and t.get("captions"):
            cap = t["captions"] if isinstance(t["captions"], dict) else {"file": t["captions"]}
            out["captions"] = dict(cap, offset=self.subtitle_offset(
                f"{where}.captions.offset", cap.get("offset", 0)) + a)
        clip = {"source": out.pop("source"), "in": a}
        if b is not None:
            clip["out"] = b
        out["clips"] = [clip]
        return out

    def title(self, i, t):
        where = f"titles[{i}]"
        if "in" in t or "out" in t:
            t = self.trimmed(where, t)
        chapters, names, posters, breaks = [], [], [], []
        most = chapter_limit(self.built_as())
        if len(t.get("chapters", [])) > most:
            self.err(f"{where}.chapters", f"{len(t['chapters'])} chapters; "
                     f"{FORMAT_NAMES[self.built_as()]} title has at most {most}"
                     + ("" if self.built_as() == "bluray" else f" (a Blu-ray {BD_CHAPTERS})"),
                     code="too_many_chapters", n=len(t["chapters"]), max=most)
        for j, c in enumerate(t.get("chapters", [])):
            spec = c if isinstance(c, dict) else {"time": c}
            try:
                chapters.append(parse_time(spec["time"]))
                posters.append(parse_time(spec["poster"]) if "poster" in spec else None)
            except ValueError as e:
                self.err(f"{where}.chapters[{j}]", str(e))
                continue
            names.append(one_line(spec.get("name")) or None)
            two = _picture_label(spec.get("name")) or ""
            breaks.append(two if "\n" in two else None)
        if not chapters or chapters[0] != 0.0:
            if chapters and min(chapters) > 0:
                chapters.insert(0, 0.0)
                names.insert(0, None)
                breaks.insert(0, None)
                posters.insert(0, None)
            elif not chapters:
                chapters, names, posters, breaks = [0.0], [None], [None], [None]
        if any(b <= a for a, b in zip(chapters, chapters[1:])):
            self.err(f"{where}.chapters", "chapter times must be strictly increasing",
                     code="chapters_order")
        audio = self.title_audio(t)
        codec = audio.get("codec", "ac3")
        if codec not in ("ac3", "lpcm", "dts"):
            self.err(f"{where}.audio.codec", "must be ac3, lpcm or dts")
        # DTS is copied from the sources (never encoded): 5.1 by default, and
        # its bitrate (1536k at most on a DVD, refined from the source at
        # build time) is the source's
        channels = audio.get("channels", 6 if codec == "dts" else 2)
        if codec == "dts":
            bitrate = 1_536_000
            if "bitrate" in audio:
                self.warnings.append(f"{where}.audio.bitrate is ignored for dts (the source's "
                                     "own rate)")
            if audio.get("passthrough") is False:
                self.err(f"{where}.audio.passthrough", "DTS is copied from the sources; it "
                         "cannot be encoded")
        else:
            bitrate = self.bitrate(f"{where}.audio.bitrate",
                                   audio.get("bitrate", "448k" if channels == 6 else "192k"),
                                   448_000 if channels == 6 else 192_000)
        if codec == "ac3" and not 64_000 <= bitrate <= 448_000:
            self.err(f"{where}.audio.bitrate", "AC-3 bitrate must be between 64k and 448k",
                     code="ac3_bitrate_range")
        if codec == "lpcm" and channels != 2:
            self.err(f"{where}.audio.channels", "5.1 needs AC-3; LPCM is stereo only")
        elif channels == 6 and bitrate < 384_000:
            self.warnings.append(f"{where}.audio.bitrate {bitrate // 1000}k is low for 5.1 "
                                 "(384k or 448k recommended)")
        if codec == "lpcm" and "bitrate" in audio:
            self.warnings.append(f"{where}.audio.bitrate is ignored for lpcm (fixed 1536k)")
        # (LPCM's bits and dither, DECISIONS §216)
        lpcm_bits, dither = audio.get("lpcm_bits", "auto"), audio.get("dither")
        if lpcm_bits not in LPCM_BITS or isinstance(lpcm_bits, bool):
            self.err(f"{where}.audio.lpcm_bits", "must be auto, 16 or 24 (ffmpeg writes LPCM "
                     "at 16 or 24 bits; a 20-bit source is kept whole at 24)",
                     code="lpcm_bits")
            lpcm_bits = "auto"
        if dither is not None and dither not in DITHERS:
            self.err(f"{where}.audio.dither", "must be triangular, triangular_hp, shibata or "
                     "none", code="dither")
            dither = None
        for key in ("lpcm_bits", "dither"):
            if key in audio and codec != "lpcm":
                self.warnings.append(f"{where}.audio.{key} is for lpcm; it is ignored for {codec}")
        show = None
        clips = []
        if sum(k in t for k in ("source", "slideshow", "clips")) > 1:
            self.err(where, "give one of source, slideshow or clips", code="title_no_source")
        if "clips" in t:
            for j, c in enumerate(t["clips"]):
                cw = f"{where}.clips[{j}]"
                try:
                    start = parse_time(c.get("in", 0))
                    end = parse_time(c["out"]) if "out" in c else None
                except ValueError as e:
                    self.err(cw, str(e))
                    start, end = 0.0, None
                if end is not None and end <= start:
                    self.err(f"{cw}.out", "must be after in", code="out_before_in")
                clip = Clip(self.file(f"{cw}.source", c["source"]), start, end)
                if is_image(c["source"]):
                    if "in" in c or "out" in c:
                        self.err(cw, "a still picture has no in or out; give its duration")
                    try:
                        clip.hold = parse_time(c.get("duration", STILL_DEFAULT))
                    except ValueError as e:
                        self.err(f"{cw}.duration", str(e))
                        clip.hold = STILL_DEFAULT
                    # (no longest: a picture is held as long as it is asked; §317)
                    if clip.hold < 0.5:
                        self.err(f"{cw}.duration", "must be 0.5 s or more")
                    clip.start, clip.end, clip.fit = 0.0, None, c.get("fit")
                elif "duration" in c or "fit" in c:
                    self.err(cw, "duration and fit are for still pictures; a video is "
                                 "trimmed with in and out")
                clip.transition = c.get("transition", "cut")
                clip.transition_duration = float(c.get("transition_duration", 0.5))
                clips.append(clip)
            source = clips[0].source
            if "audio_tracks" in t:
                self.err(f"{where}.audio_tracks", "a title made of clips uses the clips' own "
                         "sound (one track)")
            if audio.get("passthrough") or codec == "dts":
                self.err(f"{where}.audio.passthrough" if audio.get("passthrough")
                         else f"{where}.audio.codec", "clips are joined, so their sound is "
                         "encoded again (AC-3 or LPCM)")
        elif "slideshow" in t:
            show = self.slideshow(where, t["slideshow"])
            # the picture show is rendered into the cache; that file is the source
            tdisc = dataclasses.replace(self._disc, aspect=t.get("aspect") or self._disc.aspect)
            source = slideshow.output_path(self.base, show, tdisc)
            show.auto_chapters = "chapters" not in t
            if "chapters" not in t:
                chapters = show.chapter_times()
                names, posters = [None] * len(chapters), [None] * len(chapters)
        elif "source" in t:
            source = self.file(f"{where}.source", t["source"])
        else:
            # an empty slot (a project made from a project template, §184):
            # nothing to build from yet; said, never a crash
            source = None
            msg = f"title {t['id']!r} has no recording yet: add its video"
            if self.check_files and not self.slots:
                self.err(f"{where}.source", msg, code="no_recording", title=t["id"])
            else:
                self.warnings.append(msg)
        if clips and "chapters" not in t:
            # a chapter at every clip; their times are known once the clips
            # are measured (clips.apply), their number now
            chapters = [float(k) for k in range(len(clips))]
            names, posters = [None] * len(clips), [None] * len(clips)
        if "audio_tracks" in t:
            tracks = [AudioTrack(
                source=self.file(f"{where}.audio_tracks[{j}].source", a["source"])
                if a.get("source") else source,
                stream=a.get("stream", 0), lang=a.get("lang"), default=bool(a.get("default")))
                for j, a in enumerate(t["audio_tracks"])]
            if sum(1 for a in tracks if a.default) > 1:
                self.err(f"{where}.audio_tracks", "only one audio track can be the default",
                         code="one_default_audio")
            # (the format it is built as: --format bluray takes a DVD
            # project's 9 tracks; §358)
            most = audio_track_limit(self.built_as())
            if len(tracks) > most:
                self.err(f"{where}.audio_tracks", f"{len(tracks)} audio tracks; "
                         f"{FORMAT_NAMES[self.built_as()]} title has at most {most}"
                         + ("" if self.built_as() == "bluray" else f" (a Blu-ray {BD_AUDIO_TRACKS})"),
                         code="too_many_audio_tracks", n=len(tracks), max=most)
        else:
            tracks = [AudioTrack(source=source, stream=0, lang=audio.get("lang"))]
        subs = [SubtitleTrack(file=self.file(f"{where}.subtitles[{j}].file", sub["file"]),
                              lang=sub.get("lang"), default=bool(sub.get("default")),
                              position=sub.get("position", "bottom"), color=sub.get("color"),
                              offset=self.subtitle_offset(f"{where}.subtitles[{j}].offset",
                                                          sub.get("offset", 0)),
                              forced=bool(sub.get("forced")),
                              style=dict(sub["style"]) if sub.get("style") else None)
                for j, sub in enumerate(t.get("subtitles", []))]
        # (a track's own margin as the disc's: the frame's height or more
        # puts every line off the picture; DECISIONS §314, §338)
        frame_h = STANDARDS[self._disc.standard][1]
        for j, sub in enumerate(subs):
            if sub.style and isinstance(sub.style.get("margin"), int) and sub.style["margin"] >= frame_h:
                self.err(f"{where}.subtitles[{j}].style.margin", f"must be less than the frame's "
                         f"height ({frame_h}): the lines would be off the picture",
                         code="subtitle_margin", h=frame_h)
        if sum(1 for sub in subs if sub.default) > 1:
            self.err(f"{where}.subtitles", "only one subtitle track can be the default",
                     code="one_default_subtitle")
        title = Title(
            id=t["id"], name=one_line(t.get("name")) or t["id"], source=source,
            chapters=chapters, audio_codec=codec, audio_bitrate=bitrate, audio_channels=channels,
            audio_channels_given="channels" in audio,
            end_action=t.get("end_action", "stop"), audio_tracks=tracks, subtitles=subs,
            remote_menu=t.get("remote_menu"), chapter_names=names, chapter_breaks=breaks,
            chapter_posters=posters,
            slideshow=show, clips=clips, clip_chapters=bool(clips) and "chapters" not in t,
            video_bitrate=self.bitrate(f"{where}.video_bitrate", t["video_bitrate"])
            if "video_bitrate" in t else None,
            web_quality=t.get("web_quality"),
            audio_passthrough=bool(audio.get("passthrough")) or codec == "dts",
            aspect=t.get("aspect"),
            scan=t.get("scan", "auto"),
            transcode=t.get("transcode", True),
            picture=self.file(f"{where}.picture", t.get("picture")),
            prohibit=self.prohibit(where, t),
            fit=t.get("fit", "fit"),
            background_color=t.get("background_color"),
            audio_delay=int(audio.get("delay_ms", 0)),
            audio_gain=float(audio.get("gain_db", 0)),
            loudness=float(audio["loudness"]) if audio.get("loudness") is not None else None,
            loudness_from_disc="loudness" not in t.get("audio", {}),
            tone_map=t.get("tone_map", True),
            lpcm_bits=lpcm_bits, dither=dither,
        )
        changed = [k for k in ("delay_ms", "gain_db", "loudness") if audio.get(k)]
        if changed and title.audio_passthrough:
            self.err(f"{where}.audio.{changed[0]}", "the sound is copied as it is "
                     "(passthrough or DTS), so it cannot be moved or made louder",
                     code="sound_copied")
        if show and ("fit" in t or "background_color" in t):
            self.err(f"{where}.fit" if "fit" in t else f"{where}.background_color",
                     "a slideshow has its own fit and background_color")
        if "angles" in t:
            title.angles = [self.file(f"{where}.angles[{j}]", a) for j, a in enumerate(t["angles"])]
            if clips or show:
                self.err(f"{where}.angles", "angles are for a title from one video file")
            if not t.get("transcode", True):
                self.err(f"{where}.angles", "angles are encoded to line up; the picture cannot "
                                             "be used as it is (transcode: false)")
            most = angle_limit(self.built_as())
            if len(title.angles) > most:
                self.err(f"{where}.angles", f"{len(title.angles)} angles besides the source; "
                         f"{FORMAT_NAMES[self.built_as()]} title has at most {most} "
                         f"({most + 1} with the source)",
                         code="too_many_angles", n=len(title.angles), max=most)
        if "buttons" in t:
            self.title_buttons(where, t, title)
        if "captions" in t:
            cap = t["captions"] if isinstance(t["captions"], dict) else {"file": t["captions"]}
            title.captions = self.file(f"{where}.captions", cap["file"])
            title.captions_offset = self.subtitle_offset(f"{where}.captions.offset",
                                                         cap.get("offset", 0))
            if self._disc.standard != "NTSC":
                self.err(f"{where}.captions", "line-21 closed captions are for NTSC discs",
                         code="captions_ntsc")
        if title.picture and (clips or show):
            self.err(f"{where}.picture", "a picture is for a title from a sound file")
        if not title.transcode:
            if clips or show:
                self.err(f"{where}.transcode", "only a title from one video file can use its "
                                               "picture as it is")
            for key in ("video_bitrate", "scan"):
                if key in t:
                    self.err(f"{where}.{key}", "the picture is not encoded (transcode: false)")
        if title.scan in ("pulldown", "ivtc") and self._disc.standard != "NTSC":
            self.err(f"{where}.scan", "3:2 pulldown is for NTSC discs (PAL plays film at 25 fps)",
                     code="pulldown_ntsc")
        if title.video_bitrate is not None and not 1_000_000 <= title.video_bitrate <= 8_000_000:
            self.err(f"{where}.video_bitrate", "must be between 1M and 8M",
                     code="video_bitrate_range")
        if title.audio_passthrough and codec == "lpcm":
            self.err(f"{where}.audio.passthrough", "only AC-3 or DTS audio can be copied "
                                                   "unchanged")
        if title.audio_bps > 8_800_000:
            self.err(f"{where}.audio_tracks",
                     f"{len(tracks)} {codec} tracks need {title.audio_bps / 1e6:.2f} Mbit/s; "
                     "DVD allows 9.8 Mbit/s in total and video needs at least 1")
        return title

    def title_buttons(self, where, t, title):
        """A title's buttons over its picture (DVD; not with subtitles:
        the player lights a button in the subpicture stream it shows)."""
        colours = t.get("button_colors", {})
        title.button_highlight = colours.get("highlight", self.themed("highlight_color"))
        title.button_select = colours.get("select", self.themed("select_color"))
        ids = set()
        for j, b in enumerate(t["buttons"]):
            bw = f"{where}.buttons[{j}]"
            try:
                start = parse_time(b["start"])
                end = parse_time(b["end"]) if b.get("end") is not None else None
            except ValueError as e:
                self.err(bw, str(e))
                continue
            if end is not None and end <= start:
                self.err(f"{bw}.end", "must be after start", code="end_before_start")
            if b["id"] in ids:
                self.err(f"{bw}.id", f"another button of the title is {b['id']!r}")
            ids.add(b["id"])
            x, y, w, h = b["x"], b["y"], b["width"], b["height"]
            if x + w > self._disc.width or y + h > self._disc.height:
                self.err(bw, f"the button ({x}, {y}, {w} x {h}) is not inside the "
                             f"{self._disc.width} x {self._disc.height} picture")
            title.buttons.append(TitleButton(b["id"], start, end, x, y, w, h, b["action"]))
        if title.subtitles:
            self.err(f"{where}.buttons", "a title with buttons over its picture cannot have "
                                         "subtitles yet: the player lights the buttons in the "
                                         "subtitle stream it shows")
        for a, b in button_stretches(title):
            shown = [x for x in title.buttons
                     if x.start <= a and (x.end is None or b is not None and x.end >= b)]
            if len(shown) > 36:
                self.err(f"{where}.buttons", f"{len(shown)} buttons at {a:.3f} s (at most 36 at a time)")
        times = sorted(set(button_times(title)) | {c for c in title.chapters if c > 0})
        for a, b in zip(times, times[1:]):
            if b - a < MIN_BUTTON_GAP:
                self.err(f"{where}.buttons", f"buttons appear or go at {a:.3f} s and {b:.3f} s, "
                                             f"with a chapter or each other: leave at least "
                                             f"{MIN_BUTTON_GAP} s between them (a DVD changes its "
                                             "buttons once a VOBU, about half a second)")
                break

    _BUILT_IN = {"highlight_color": DEFAULT_HIGHLIGHT, "select_color": DEFAULT_SELECT,
                 "text_color": DEFAULT_TEXT, "background_color": "#000000",
                 "font_size": DEFAULT_FONT_SIZE, "highlight_width": 3}

    def themed(self, key, built_in=None):
        """The disc theme's `key`, else the built-in default (`built_in`
        where a kind of menu has its own)."""
        theme = getattr(self, "_theme", {})
        return theme[key] if key in theme else \
            (built_in if built_in is not None else self._BUILT_IN[key])

    def default_highlight(self, m, b):
        """A button's highlight when it gives none: the menu's
        highlight_style, else the theme's, else frame for a picture and
        underline for text; a picture never takes underline (DECISIONS §338)."""
        style = m.get("highlight_style") or getattr(self, "_theme", {}).get("highlight_style")
        if b.get("image"):
            return style if style in ("shape", "frame") else "frame"
        return style or "underline"

    def themed_duration(self, m):
        """A menu's loop length: its own, else (a still menu with no music)
        the theme's menu_duration, else None (the video / music, or 5 s)."""
        if m.get("duration"):
            return float(m["duration"])
        if m.get("background_video") or m.get("audio"):
            return None
        d = getattr(self, "_theme", {}).get("menu_duration")
        return float(d) if d else None

    def menu(self, i, m, disc):
        where = f"menus[{i}]"
        size = m.get("font_size", self.themed("font_size"))
        tcolor = m.get("text_color", self.themed("text_color"))
        # elements switched off in the Layers panel (`hidden`) are not on the disc
        hidden = {b["id"] for b in m["buttons"] if b.get("hidden")}
        m = dict(m, buttons=[b for b in m["buttons"] if not b.get("hidden")],
                 texts=[t for t in m.get("texts", []) if not t.get("hidden")],
                 shapes=[s for s in m.get("shapes", []) if not s.get("hidden")],
                 images=[p for p in m.get("images", []) if not p.get("hidden")])
        if hidden:
            for b in m["buttons"]:
                if any(v in hidden for v in b.get("nav", {}).values()):
                    b = b.copy()
                    b["nav"] = {k: v for k, v in b["nav"].items() if v not in hidden}
                    m["buttons"] = [b if x["id"] == b["id"] else x for x in m["buttons"]]
            if m.get("default_button") in hidden:
                m = dict(m, default_button=None)
            if not m["buttons"]:
                self.err(f"{where}.buttons", "every button is hidden: a menu needs at least one",
                         code="all_buttons_hidden")
        buttons = [Button(id=b["id"], label=(_picture_label(b.get("label", "")) if "thumbnail" in b
                                             else one_line(b.get("label", ""))),
                          x=b["x"], y=b["y"],
                          action=b["action"], size=b.get("size", size),
                          color=b.get("color", tcolor), nav=dict(b.get("nav", {})),
                          image=self.file(f"{where}.buttons[{j}].image", b.get("image")),
                          auto_activate=bool(b.get("auto_activate")),
                          highlight_image=self.file(f"{where}.buttons[{j}].highlight_image",
                                                    b.get("highlight_image")),
                          **self.style(f"{where}.buttons[{j}]", b),
                          underline=bool(b.get("underline")), strikethrough=bool(b.get("strikethrough")),
                          width=b.get("width"),
                          highlight=b.get("highlight") or (
                              "drawn" if "highlight_area" in b
                              else self.default_highlight(m, b)),
                          area=self.highlight_area(f"{where}.buttons[{j}]", b, disc),
                          override=b.get("override"), audio=b.get("audio"),
                          subtitle=b.get("subtitle"),
                          transition=self.file(f"{where}.buttons[{j}].transition",
                                               b.get("transition")),
                          transition_effect=b.get("transition_effect"),
                          transition_duration=float(b.get("transition_duration", 1.0)),
                          page=b.get("page", 0))
                   for j, b in enumerate(m["buttons"])]
        for j, (b, spec) in enumerate(zip(buttons, m["buttons"])):
            if "thumbnail" in spec:
                b.thumb = self.thumbnail(f"{where}.buttons[{j}].thumbnail", b, spec["thumbnail"])
        texts = [Text(text=whole(t["text"]), x=t["x"], y=t["y"], size=t.get("size", size),
                      color=t.get("color", tcolor), align=t.get("align", "left"),
                      line_spacing=t.get("line_spacing", 0), page=t.get("page", 0),
                      width=t.get("width"), height=t.get("height"),
                      vertical=bool(t.get("vertical")), underline=bool(t.get("underline")),
                      strikethrough=bool(t.get("strikethrough")),
                      animate=self.animate(f"{where}.texts[{j}].animate", t.get("animate"), False),
                      **self.style(f"{where}.texts[{j}]", t))
                 for j, t in enumerate(m.get("texts", []))]
        for j, b in enumerate(buttons):
            if b.y >= disc.height:
                self.err(f"{where}.buttons[{j}].y", f"must be < {disc.height} for {disc.standard}",
                         code="y_too_low", max=disc.height, standard=disc.standard)
        for j, t in enumerate(texts):
            if t.y >= disc.height:
                self.err(f"{where}.texts[{j}].y", f"must be < {disc.height} for {disc.standard}",
                         code="y_too_low", max=disc.height, standard=disc.standard)
        self.unique([b.id for b in buttons], f"{where}.buttons")
        ids = {b.id for b in buttons}
        page_of = {b.id: b.page for b in buttons}
        for j, b in enumerate(buttons):
            for k, v in b.nav.items():
                if v not in ids:
                    self.err(f"{where}.buttons[{j}].nav.{k}", f"no button {v!r} in this menu",
                             code="no_button_here", id=v)
                elif page_of[v] and page_of[v] != b.page:
                    self.err(f"{where}.buttons[{j}].nav.{k}", f"button {v!r} is on page "
                             f"{page_of[v]} only")
        loop = m.get("loop", "forever")
        loop = None if loop == "forever" else int(loop)
        loop_point = 0.0
        if "loop_point" in m:
            try:
                loop_point = parse_time(m["loop_point"])
            except ValueError as e:
                self.err(f"{where}.loop_point", str(e))
        fade_in = 0.0
        if "fade_in" in m:
            try:
                fade_in = parse_time(m["fade_in"])
            except ValueError as e:
                self.err(f"{where}.fade_in", str(e))
        # (a fade is as long as the menu lets it be: the build checks it
        # against the menu's length; DECISIONS §317)
        # the fade plays once: repeats start after it at the earliest
        loop_point = max(loop_point, fade_in)
        fade_out = 0.0
        if "fade_out" in m:
            try:
                fade_out = parse_time(m["fade_out"])
            except ValueError as e:
                self.err(f"{where}.fade_out", str(e))
        if "end_action" in m and loop is None:
            self.warnings.append(f"{where}.end_action is only used with a loop count")
        if m.get("buttons_at_loop") and not loop_point:
            self.err(f"{where}.buttons_at_loop", "needs a loop point (or a fade-in) to wait for")
        if m.get("default_button") and m["default_button"] not in ids:
            self.err(f"{where}.default_button", f"no button {m['default_button']!r} in this menu",
                     code="no_button_here", id=m["default_button"])
        pages = m.get("pages", 1)
        for kind, items in (("buttons", buttons), ("texts", texts),
                            ("shapes", m.get("shapes", [])), ("images", m.get("images", []))):
            for j, x in enumerate(items):
                n = x.page if hasattr(x, "page") else x.get("page", 0)
                if n > pages:
                    self.err(f"{where}.{kind}[{j}].page", f"the menu has {pages} "
                             f"page{'s' if pages > 1 else ''}")
        # (on a menu with pages each page counts its own buttons)
        count = max((len([b for b in buttons if b.page in (0, n)])
                     for n in range(1, pages + 1)), default=0)
        offset = m.get("button_offset", 0)
        if offset + count > 99:
            self.err(f"{where}.button_offset", f"buttons {offset + 1}-{offset + count}: "
                     "a remote's number keys go to 99")
        still = self.still_menu(where, m, loop)
        if still:
            # (it plays once: no second time round from after its fade-in)
            loop_point = 0.0
        return Menu(
            id=m["id"], pages=pages,
            loop=loop, loop_point=loop_point, fade_in=fade_in, fade_out=fade_out,
            end_action=m.get("end_action", "stop"),
            default_button=m.get("default_button"),
            remember_button=m.get("remember_button", True),
            buttons_at_loop=bool(m.get("buttons_at_loop")) and loop_point > 0,
            prohibit=self.prohibit(where, m),
            button_offset=m.get("button_offset", 0),
            shapes=[Shape(s["x"], s["y"], s["w"], s["h"], s.get("color", "#00000080"),
                          page=s.get("page", 0), **self.transform(s))
                    for s in m.get("shapes", [])],
            images=[Picture(self.file(f"{where}.images[{j}].file", p["file"]), p["x"], p["y"],
                            p["w"], p["h"], p.get("opacity", 1.0), page=p.get("page", 0),
                            adjust=self.adjust(f"{where}.images[{j}].adjust", p.get("adjust")),
                            animate=self.animate(f"{where}.images[{j}].animate", p.get("animate")),
                            **self.transform(p))
                    for j, p in enumerate(m.get("images", []))],
            background_adjust=self.adjust(f"{where}.background_adjust", m.get("background_adjust")),
            background_video=self.file(f"{where}.background_video", m.get("background_video")),
            background=self.file(f"{where}.background", m.get("background")),
            background_color=m.get("background_color", self.themed("background_color")),
            audio=self.file(f"{where}.audio", m.get("audio")),
            duration=self.themed_duration(m),
            highlight_color=m.get("highlight_color", self.themed("highlight_color")),
            select_color=m.get("select_color", self.themed("select_color")),
            normal_color=m.get("normal_color"),
            highlight_width=m.get("highlight_width", self.themed("highlight_width")),
            themed_width="highlight_width" not in m,
            texts=texts, buttons=buttons, still=still, return_to=m.get("return_to"),
            popup_shows=m.get("popup_shows", "buttons"),
            # (a chapter menu made an ordinary one keeps its even label frames; §368)
            even_frames=bool(m.get("even_frames")),
        )

    def still_menu(self, where, m, loop):
        """Whether a menu holds its picture (`still`, DECISIONS §213, §219).
        One with nothing that moves or sounds is a held picture; one with a
        video, music, a fade-in or animation plays once and holds its last
        picture, buttons live, instead of looping. It never plays again from
        a loop point, and a fade-out would hold black, so those are refused.
        One that times out holds for its length each time (a DVD cell's
        still time is 1 to 254 s)."""
        if not m.get("still"):
            return False
        refused = [k for k in ("fade_out", "loop_point", "buttons_at_loop") if m.get(k)]
        if refused:
            self.err(f"{where}.still", "a menu that holds its picture plays once: it has no "
                     "loop point (nor buttons waiting for one), and no fade-out (it would "
                     f"hold a black picture); it has {', '.join(refused)}",
                     code="still_moving", what=", ".join(refused))
            return False
        if loop is not None:
            seconds = self.themed_duration(m)
            if seconds is None and not (m.get("background_video") or m.get("audio")):
                seconds = 5.0
            # (a length from the video or music is checked when it is read:
            # build.inspect, DVD only)
            if seconds is not None and round(seconds) > 254:
                self.err(f"{where}.duration", f"a still menu that times out holds at most "
                         f"254 s at a time ({seconds:g} s); give it more plays (loop) instead",
                         code="still_too_long", seconds=seconds)
        return True

    def highlight_area(self, where, spec, disc):
        """A button's drawn highlight, and the highlight styles its kind of
        button can have."""
        kind = spec.get("highlight")
        area = spec.get("highlight_area")
        if kind == "underline" and spec.get("image"):
            self.err(f"{where}.highlight", "\"underline\" is for text buttons; an image "
                     "button has \"frame\", \"shape\" or \"drawn\"")
        if area is None:
            if kind == "drawn":
                self.err(f"{where}.highlight_area", "a \"drawn\" highlight needs its "
                         "highlight_area (x, y, w, h)")
            return None
        if kind not in (None, "drawn"):
            self.err(f"{where}.highlight_area", f"only for a \"drawn\" highlight (this "
                     f"button's is {kind!r})")
            return None
        if spec.get("highlight_image"):
            self.err(f"{where}.highlight_area", "a button has a highlight picture or a "
                     "drawn highlight, not both")
            return None
        a = HighlightArea(area["x"], area["y"], area["w"], area["h"],
                          form=area.get("form", "rectangle"), filled=area.get("filled", True))
        if a.x + a.w > disc.width or a.y + a.h > disc.height:
            self.err(f"{where}.highlight_area", f"({a.w}x{a.h} at {a.x},{a.y}) runs off the "
                     f"{disc.width}x{disc.height} menu")
        return a

    def thumbnail(self, where, button, spec):
        """A button's own thumbnail: a frame of the title / chapter it plays."""
        kind, tid, num = parse_action(button.action)
        title = self._titles.get(tid) if kind in ("title", "chapter") else None
        if title is None:
            self.err(where, "a thumbnail needs a title:... or chapter:... action")
            return None
        chapter = (num or 1) - 1
        if chapter >= len(title.chapters):
            return None                       # (the action itself is reported)
        follows = None
        if "time" in spec:
            try:
                time = parse_time(spec["time"])
            except ValueError as e:
                self.err(f"{where}.time", str(e))
                time = title.chapters[chapter]
        else:
            # (its own offset, else the disc's: a chapter menu made an
            # ordinary one keeps the offset it had; §368)
            offset = float(spec.get("offset", self._disc.thumbnail_offset))
            time, follows = thumb_time(title.chapters, chapter, offset), chapter
        mask_image = self.file(f"{where}.mask_image", spec.get("mask_image"))
        if mask_image and spec.get("animated"):
            self.err(f"{where}.mask_image", "a picture mask is for a still thumbnail (an "
                                            "animated one takes mask rounded or ellipse)")
        mask = spec.get("mask")
        return Thumb(title.id, time, spec["x"], spec["y"], spec["w"], spec["h"],
                     animated=bool(spec.get("animated")), chapter=follows,
                     mask=None if mask == "rectangle" else mask, mask_image=mask_image,
                     offset=float(spec.get("offset", self._disc.thumbnail_offset)))

    def title_audio(self, t):
        """A title's audio settings, with disc.audio's codec and loudness
        where the title says nothing of them (DECISIONS §338). Sound that is
        copied (passthrough, DTS) takes neither; a title of 5.1 or with an
        AC-3 bitrate of its own keeps AC-3 when the disc's codec is LPCM; a
        title's loudness null keeps its sound as recorded."""
        own = t.get("audio", {})
        dflt = self._disc_audio
        if not dflt:
            return own
        own = dict(own)
        if own.get("passthrough") or own.get("codec") == "dts":
            return own
        if "codec" in dflt and "codec" not in own and not (
                dflt["codec"] == "lpcm" and (own.get("channels") == 6 or "bitrate" in own)):
            own["codec"] = dflt["codec"]
        if "loudness" in dflt and "loudness" not in own:
            own["loudness"] = dflt["loudness"]
        return own

    def slideshow(self, where, spec):
        # (a picture's own pan and zoom, or None: the slideshow's; §338)
        own_pz = lambda s: (None if "pan_zoom" not in s else dict(s["pan_zoom"])
                            if isinstance(s["pan_zoom"], dict) else bool(s["pan_zoom"]))
        slides = [slideshow.Slide(self.file(f"{where}.slideshow.slides[{j}].image", s["image"]),
                                  float(s.get("duration", 5)), s.get("fit"), s.get("transition"),
                                  own_pz(s))
                  for j, s in enumerate(spec["slides"])]
        show = slideshow.Slideshow(
            slides=slides, transition=spec.get("transition", "crossfade"),
            transition_duration=float(spec.get("transition_duration", 1.0)),
            pan_zoom=(dict(spec["pan_zoom"]) if isinstance(spec.get("pan_zoom"), dict)
                      else bool(spec.get("pan_zoom"))),
            audio_fade=float(spec.get("audio_fade", 2.0)),
            audio=([self.file(f"{where}.slideshow.audio[{j}]", a)
                    for j, a in enumerate(spec["audio"])]
                   if isinstance(spec.get("audio"), list)
                   else self.file(f"{where}.slideshow.audio", spec.get("audio"))),
            background_color=spec.get("background_color", "#000000"),
            fit=spec.get("fit", "fit"), fit_to_audio=bool(spec.get("fit_to_audio")),
            advance=spec.get("advance", "auto"))
        if show.advance == "manual":
            # each picture a moment of video, then a still on the disc; cuts only
            if show.music:
                self.err(f"{where}.slideshow.audio", "a slideshow advanced by hand has no music")
            if spec.get("transition", "none") != "none" or any(
                    s.get("transition", "none") != "none" for s in spec["slides"]):
                self.err(f"{where}.slideshow.transition", "a slideshow advanced by hand "
                                                          "changes pictures with cuts")
            show.transition = "none"
            for s in slides:
                # (how long each plays before it is held: manual_seconds; §165)
                s.duration, s.transition = float(spec.get("manual_seconds",
                                                          slideshow.MANUAL_SECONDS)), None
        elif "manual_seconds" in spec:
            self.err(f"{where}.slideshow.manual_seconds", "is for a slideshow advanced by hand "
                                                          "(advance manual)")
        if show.fit_to_audio and not show.music:
            self.err(f"{where}.slideshow.fit_to_audio", "needs music (audio)")
        # (fitted to the music the durations are proportions; fit_to keeps each
        # longer than the fade)
        if show.fade and not show.fit_to_audio and any(s.duration <= show.fade for s in slides):
            self.err(f"{where}.slideshow.transition_duration",
                     "every slide must be longer than the cross-fade")
        return show

    def style(self, where, spec):
        """Per-element text style fields."""
        return {"font": self.file(f"{where}.font", spec.get("font")),
                "outline": spec.get("outline"), "outline_width": spec.get("outline_width", 2),
                "shadow": spec.get("shadow"), "shadow_offset": spec.get("shadow_offset", 3),
                "bold": bool(spec.get("bold", False)), "italic": bool(spec.get("italic", False)),
                "letter_spacing": int(spec.get("letter_spacing", 0) or 0),
                "kerning": spec.get("kerning", True) is not False,
                **self.transform(spec)}

    def subtitle_offset(self, where, value):
        """Seconds from a time or a timecode of the disc's standard."""
        from . import subtitles
        try:
            if isinstance(value, str) and subtitles.TIMECODE.match(value.strip()):
                return subtitles.timecode_seconds(value, self._disc.standard)
            return parse_time(value)
        except ValueError as e:
            self.err(where, str(e))
            return 0.0

    def animate(self, where, spec, scales=True):
        """An Animate from the project's `animate` object, None without one;
        `scales`: the object can grow (pictures)."""
        if not spec:
            return None
        if "keys" in spec:
            return self.key_frames(where, spec)
        if "scale" in spec and not scales:
            self.err(f"{where}.scale", "a text moves and fades in; only a picture grows")
        a = Animate(float(spec.get("start", 0)), float(spec.get("duration", 1)),
                    int(spec.get("dx", 0)), int(spec.get("dy", 0)),
                    float(spec.get("scale", 1)), bool(spec.get("fade")))
        if (a.dx, a.dy, a.scale, a.fade) == (0, 0, 1.0, False):
            self.warnings.append(f"{where}: it neither moves, grows nor fades in")
            return None
        return a

    def key_frames(self, where, spec):
        """An Animate of key frames (`animate.keys`, §247): at each time the
        object is (dx, dy) from where it is placed, at that opacity; between
        two it moves and fades linearly; before the first and after the last
        it stays as they say."""
        others = sorted(k for k in spec if k != "keys")
        if others:
            self.err(f"{where}.keys", f"key frames say everything themselves: not with "
                                      f"{', '.join(others)}", code="keys_and_more")
            return None
        keys = tuple((float(k.get("t", 0)), int(k.get("dx", 0)), int(k.get("dy", 0)),
                      float(k.get("opacity", 1))) for k in spec["keys"])
        if len(keys) < 2:
            self.err(f"{where}.keys", "key frames need at least two (where it starts and "
                                      "where it goes)", code="keys_too_few")
            return None
        if any(b[0] <= a[0] for a, b in zip(keys, keys[1:])):
            self.err(f"{where}.keys", "each key frame's time (t) must be later than the one "
                                      "before it", code="keys_order")
            return None
        if len({k[1:] for k in keys}) == 1:
            self.warnings.append(f"{where}: its key frames neither move nor fade it")
            return None
        return Animate(keys[0][0], keys[-1][0] - keys[0][0], keys=keys)

    def adjust(self, where, spec):
        """An Adjust from the project's `adjust` object, None when it leaves
        the picture as it is."""
        if not spec:
            return None
        crop = spec.get("crop")
        if crop:
            if crop["x"] + crop["w"] > 1.0001 or crop["y"] + crop["h"] > 1.0001:
                self.err(f"{where}.crop", "the crop goes past the picture's edge "
                                          "(x + w and y + h are at most 1)")
            crop = (crop["x"], crop["y"], crop["w"], crop["h"])
            if crop == (0, 0, 1, 1):
                crop = None
        a = Adjust(crop, spec.get("brightness", 0.0), spec.get("contrast", 1.0),
                   spec.get("saturation", 1.0))
        return None if a == Adjust() else a

    @staticmethod
    def transform(spec):
        """Rotation (degrees clockwise, kept within 0-360) and flip of an object."""
        return {"rotate": float(spec.get("rotate", 0) or 0) % 360, "flip": spec.get("flip")}

    ITEM_RE = re.compile(r"^([A-Za-z0-9_-]{1,100})(?::([1-9][0-9]*)(?:-([1-9][0-9]*))?)?$")

    def playlist(self, i, pl):
        where = f"playlists[{i}]"
        items = []
        for j, spec in enumerate(pl["items"]):
            m = self.ITEM_RE.match(spec)
            if not m:
                self.err(f"{where}.items[{j}]", f"{spec!r} is not <title>, <title>:<n> or "
                                                 "<title>:<first>-<last>")
                continue
            tid, a, b = m.groups()
            if len(a or "") > 3 or len(b or "") > 3:
                # (no format has a chapter past 999; and int() stops at 4300
                # digits with a ValueError: §397)
                self.err(f"{where}.items[{j}]", f"{_shown(spec)!r}: a title has at most 999 "
                                                 "chapters")
                continue
            if a is None:
                items.append(PlaylistItem(tid))
            else:
                items.append(PlaylistItem(tid, int(a), int(b) if b else int(a)))
        return Playlist(pl["id"], one_line(pl.get("name")) or pl["id"], items, pl.get("end_action", "stop"),
                        pl.get("order", "sequential"))

    @staticmethod
    def _line_pitch(disc, size):
        """How far apart drawtext puts two lines of the menu font at `size`
        (its height from the hhea table; 1.45 sizes without a font)."""
        font = _label_font(disc)
        return math.ceil((font.line_height() if font is not None else 1.45) * size)

    @staticmethod
    def _tall(disc):
        """How high a line of the menu font reaches, in sizes (its ascender
        and descender; 1.45 without a font)."""
        font = _label_font(disc)
        return sum(font.extent()) if font is not None else 1.45

    def chapter_menus(self, i, title, spec, disc, default_menu, own=None):
        """Expand auto_chapter_menu into one or more pages of thumbnails.
        `own`: the keys the title gives itself; a problem with a key taken
        from disc.chapter_menu is said there, once (§376)."""
        mine = f"titles[{i}].auto_chapter_menu"
        own = set(spec) if own is None else own

        def at(*keys):
            """Where a problem with these keys is said: the title's
            auto_chapter_menu when it gives one of them (or none comes from
            the disc), else disc.chapter_menu."""
            if any(k in own for k in keys) or not any(k in self._disc_cm for k in keys):
                return mine
            return "disc.chapter_menu"
        base_id = spec.get("id", f"chapters_{title.id}")
        back = spec.get("back", default_menu)
        fmt = spec.get("label_format", "Chapter {n}")
        H = disc.height
        k = H / 480
        per_page = spec.get("chapters_per_page", CHAPTERS_PER_PAGE)
        # (inside the title-safe area unless a margin is given: a margin of
        # one's own is kept, and said when it reaches outside; §197)
        margin = spec.get("margin", safe_margin(disc.width))
        # (seven a page and more: labels a size smaller, as their columns are narrower)
        label_size = spec.get("label_size", 22 if per_page <= 6 else 20)
        nav_size = spec.get("nav_size", 26)
        heading_size = spec.get("heading_size", 32)
        offset = float(spec.get("thumbnail_offset", disc.thumbnail_offset))
        # (where the heading and the labels go, the page number after the
        # heading and the pictures' shape; DECISIONS §181)
        heading_align = spec.get("heading_align", "left")
        label_align = spec.get("label_align", "left")
        page_format = spec.get("page_format", PAGE_FORMAT)
        if not _page_format_ok(page_format):
            self.err(f"{at('page_format')}.page_format",
                     "takes {p} (the page) and {pages} (how many), and no other {...}")
            page_format = PAGE_FORMAT
        mask = spec.get("thumbnail_mask")
        mask = None if mask == "rectangle" else mask
        n = len(title.chapters)
        # (a field of n that reaches into it ({n.real}, {n[0]}) or a spec that
        # does not suit it or is wider than a label is said, and the default
        # is used meanwhile; every chapter's number is tried, as a nested
        # width ({n:{n}}) grows with it; §399)
        try:
            for ci in range(n):
                _chapter_label(fmt, ci + 1)
        except LabelFormatError as e:
            self.err(f"{at('label_format')}.label_format",
                     f"{fmt!r} cannot be filled in for chapter {ci + 1}: {e}")
            fmt = "Chapter {n}"
        # (a name with a line break of its own is two lines there; §448)
        names = [(title.chapter_breaks[ci] if ci < len(title.chapter_breaks) else None)
                 or (title.chapter_names[ci] if ci < len(title.chapter_names) else None)
                 or _chapter_label(fmt, ci + 1) for ci in range(n)]
        tall = self._tall(disc)
        # (labels off: the pictures alone, larger, in the labels' room, and
        # the frame round the selected picture shows the selection whatever
        # label_frame says, as there is no label to light up; §389)
        labelled = spec.get("labels", True) is not False
        # (how the selected chapter is shown: frames (label_frame says which
        # round a label), or a line under the picture and no frame at all;
        # DECISIONS §393)
        line = spec.get("selection", "frame") == "line"
        if not labelled and not line and spec.get("label_frame") == "none":
            self.warn(f"{at('label_frame')}.label_frame: \"none\" leaves nothing to "
                      "show the selected chapter without labels; the frame round the "
                      "picture shows it (for no frame, \"selection\": \"line\" draws a "
                      "line under the picture instead)")
        try:
            grid = chapter_grid(per_page, disc.width, H, margin, label_size, heading_size,
                                nav_size, tall=tall, labels=labelled)
        except ValueError as e:
            self.err(at("chapters_per_page", "margin", "label_size", "heading_size", "nav_size"),
                     str(e))
            grid = chapter_grid(CHAPTERS_PER_PAGE, disc.width, H, labels=labelled)
            per_page = CHAPTERS_PER_PAGE
            # (and the sizes that grid is laid out with: the rest of the menu
            # is made only to find more problems, and a size such as 1e308
            # would measure as infinity; §397)
            margin, label_size, heading_size, nav_size = safe_margin(disc.width), 22, 32, 26
        # (a name of any length (§310): past 120 characters only its first
        # and last characters can show in two lines of a label, so the rest
        # is left out before the labels are fitted, which would otherwise
        # take minutes)
        names = [_ends(x, 4 * grid["label_w"] + 4 * label_size, max(2, label_size - 2), disc)
                 for x in names]
        # (a label too long for one line takes two, when the pictures keep
        # three quarters of their height or more for it: the names of
        # teams, not "Chapter 1". When two lines still cut a name, a size
        # smaller is tried, unless the size is one's own: a wide font (the
        # Mac's) needs it at eight a page; §197)
        lines = 1
        if labelled and any("\n" in x or _label_width(x, label_size, disc) > grid["label_w"]
                            for x in names):
            sizes = [label_size] + ([label_size - 2] if "label_size" not in spec
                                    and label_size > 18 else [])
            chosen = None
            for size in sizes:
                try:
                    one = chapter_grid(per_page, disc.width, H, margin, size, heading_size,
                                       nav_size, tall=tall)
                    two = chapter_grid(per_page, disc.width, H, margin, size, heading_size,
                                       nav_size, 2, self._line_pitch(disc, size), tall)
                except ValueError:
                    break
                # (only where two lines are taken at the size asked for)
                if two["thumb_h"] < 0.75 * one["thumb_h"]:
                    break
                if chosen is None:
                    chosen = (two, size)
                if all(_fits_lines(x, two["label_w"], size, disc, 2) for x in names):
                    chosen = (two, size)
                    break
            if chosen is not None:
                (grid, label_size), lines = chosen, 2
        if lines == 1:
            names = [x.replace("\n", " ") for x in names]
        # (the frames round the labels: as high as the page's tallest, so a
        # label of one line beside one of two is not a shorter frame; by
        # default when the labels take two lines; or none at all, the
        # selected label's letters showing it; DECISIONS §229)
        label_frame = (spec.get("label_frame") or ("even" if lines > 1 else "fit")) \
            if labelled and not line else "fit"
        cols, thumb_w, thumb_h = grid["cols"], grid["thumb_w"], grid["thumb_h"]
        safe = safe_margin(disc.width)
        if min(grid["left"], grid["xs"][0]) < safe or \
                max(grid["xs"][-1] + thumb_w, grid["label_xs"][-1] + grid["label_w"]) \
                > disc.width - safe:
            self.warn(f"{at('margin')}.margin: {margin} puts the pictures, labels or BACK "
                      f"outside the title-safe area (left out, the margin is "
                      f"{safe} and keeps them in it)")
        row_y = grid["row_y"]
        nav_y = nav_row(H, nav_size, tall)
        pages = [list(range(s, min(s + per_page, n))) for s in range(0, n, per_page)]
        ids = [base_id] + [f"{base_id}_{p}" for p in range(2, len(pages) + 1)]
        # (a page's own background, music, heading and colours, over the
        # menu's; one past the last page waits for the chapters to reach it; §471)
        own_pages = [page_spec(spec, p) for p in range(len(pages))]
        if spec.get("animated_thumbnails") and not any(x.get("background_video") for x in own_pages):
            self.warn(f"{at('animated_thumbnails', 'background_video')}.animated_thumbnails "
                      "needs background_video; the thumbnails stay still")
        still = self.still_menu(at("still", "fade_out", "loop_point", "buttons_at_loop"),
                                spec, None)
        out = []
        for p, chaps in enumerate(pages):
            buttons = []
            page = own_pages[p]
            given = (spec.get("pages") or [])[p:p + 1]
            given = given[0] if given and given[0] else {}

            def place(key, p=p, given=given):
                return f"{at('pages')}.pages[{p}].{key}" if key in given else f"{at(key)}.{key}"
            color = page.get("text_color", self.themed("text_color"))
            heading = one_line(page.get("title", title.name))
            # (two names cut to the same label keep their ends; §193)
            labels = _fit_apart([names[ci] for ci in chaps], grid["label_w"], label_size,
                                disc, lines) if labelled else [""] * len(chaps)
            for slot, ci in enumerate(chaps):
                col, row = slot % cols, slot // cols
                x = grid["xs"][col]
                y = row_y[row]
                # grab the thumbnail a little after the chapter start (avoids
                # black frames at cuts); clamped to the media length later
                poster = title.chapter_posters[ci] if ci < len(title.chapter_posters) else None
                label = labels[slot]
                if lines > 1:
                    label = _wrap_label(label, grid["label_w"], label_size, disc)
                lx = grid["label_xs"][col]
                if label_align == "center" and label:
                    w = max(_label_width(x, label_size, disc) for x in label.split("\n"))
                    lx = max(0, min(disc.width - math.ceil(w), round(x + (thumb_w - w) / 2)))
                # (the line: as wide as the picture, LINE_H high, 2 under it,
                # in the 8 between the picture and its label; §393)
                buttons.append(Button(
                    id=f"ch{ci + 1}",
                    label=label, x=lx,
                    y=y + thumb_h + 8, action=f"chapter:{title.id}:{ci + 1}", size=label_size,
                    color=color, highlight="drawn" if line
                    else "shape" if label_frame == "none" else "frame",
                    area=HighlightArea(x, y + thumb_h + 2, thumb_w, LINE_H) if line else None,
                    thumb=Thumb(title.id,
                                poster if poster is not None
                                else thumb_time(title.chapters, ci, offset),
                                x, y, thumb_w, thumb_h,
                                animated=bool(spec.get("animated_thumbnails")),
                                chapter=None if poster is not None else ci, offset=offset,
                                mask=mask)))
            # (BACK under the first picture, NEXT ending under the last, PREV
            # short of it; §197)
            left = grid["left"]
            nav_x = left
            next_label, prev_label = spec.get("next_label", "NEXT"), spec.get("prev_label", "PREV")
            next_x = min(560, disc.width - left
                         - math.ceil(_label_width(next_label, nav_size, disc)))
            prev_x = min(400, (next_x if p + 1 < len(pages) else disc.width - left) - 40
                         - math.ceil(_label_width(prev_label, nav_size, disc)))
            if back:
                buttons.append(Button(id="back", label=spec.get("back_label", "BACK"), x=nav_x,
                                      y=nav_y, action=back, size=nav_size, color=color))
            if p > 0:
                buttons.append(Button(id="prev", label=prev_label, x=prev_x,
                                      y=nav_y, action=f"menu:{ids[p - 1]}", size=nav_size,
                                      color=color))
            if p + 1 < len(pages):
                buttons.append(Button(id="next", label=next_label, x=next_x,
                                      y=nav_y, action=f"menu:{ids[p + 1]}", size=nav_size,
                                      color=color))
            # (BACK, PREV and NEXT: left and right among themselves, round;
            # left to the remote's geometry, Right on BACK went up into the
            # pictures when the page had no PREV; DECISIONS §171)
            row = [b for b in buttons if b.id in ("back", "prev", "next")]
            if len(row) > 1:
                for i, b in enumerate(row):
                    b.nav.update(left=row[i - 1].id, right=row[(i + 1) % len(row)].id)
            page_label = page_format.format(p=p + 1, pages=len(pages)) if len(pages) > 1 else ""
            # (a heading longer than the margins allow is cut, its page kept; §197)
            room = disc.width - 2 * left - _label_width(page_label, heading_size, disc)
            shown = _fit_label(heading, room, heading_size, disc) if heading else heading
            hx = left
            if heading_align == "center" and shown == heading:
                # (between the margins; a heading wider than that starts at the margin)
                w = _label_width(shown + page_label, heading_size, disc)
                hx = max(left, round(left + (disc.width - 2 * left - w) / 2))
            out.append(Menu(
                id=ids[p],
                background_video=self.file(place("background_video"), page.get("background_video")),
                background=self.file(place("background"), page.get("background")),
                background_color=page.get("background_color",
                                          self.themed("background_color", DEFAULT_BG)),
                audio=self.file(place("audio"), page.get("audio")),
                duration=self.themed_duration(page),
                highlight_color=page.get("highlight_color", self.themed("highlight_color")),
                select_color=page.get("select_color", self.themed("select_color")),
                normal_color=page.get("normal_color"),
                highlight_width=self.themed("highlight_width"),
                themed_width=True,
                texts=[Text(shown + page_label, hx, heading_y(H), heading_size, color)],
                buttons=buttons, generated=True,
                still=still,
                return_to=spec.get("return_to"),
                even_frames=label_frame == "even",
            ))
        return out

    def check_refs(self, project, user_menu_ids):
        def check(where, action, allow_chapter=True, allow_resume=False, allow_last=False,
                  domain=None):
            """`domain`: where a script may run ("menu": a menu's button or
            time-out, "title": a title's button or end, a playlist's end)."""
            kind, target, num = parse_action(action)
            if kind == "commands":
                if domain is None:
                    self.err(where, "commands:... runs on a menu's or a title's button, a menu's "
                                    "time-out or the end of a title or playlist")
                elif target not in project.scripts:
                    if f"scripts.{target}" not in [i["path"] for i in self.issues]:
                        self.err(where, f"no script with id {target!r}", code="no_script",
                                 id=target)
                else:
                    used.add(target)
                    for a in project.plays(action):
                        check(f"{where} (script {target!r})", a, allow_chapter,
                              allow_last=domain == "title")
            elif kind == "page":
                self.err(where, "page:... is for the buttons of a menu with pages")
            elif kind == "resume" and not allow_resume:
                self.err(where, "resume is only for menu buttons", code="resume_menu_only")
            elif kind == "lastmenu" and not allow_last:
                self.err(where, "lastmenu is only for the end of titles and playlists "
                                "(and overrides)")
            elif kind == "lastmenu" and not project.menus:
                self.err(where, "lastmenu needs a menu", code="lastmenu_no_menu")
            elif kind == "menu" and project.menu(target) is None:
                self.err(where, f"no menu with id {target!r}", code="no_menu", id=target)
            elif kind == "menu" and num and num not in [b.id for b in project.menu(target).buttons]:
                self.err(where, f"menu {target!r} has no button {num!r}", code="menu_no_button",
                         menu=target, button=num)
            elif kind == "audio" and num > len(project.audio_langs):
                self.err(where, f"no audio stream {num} (titles have "
                                f"{len(project.audio_langs)})", code="no_audio_stream",
                         n=num, have=len(project.audio_langs))
            elif kind == "subtitle" and num > len(project.subtitle_langs):
                self.err(where, f"no subtitle stream {num} (titles have "
                                f"{len(project.subtitle_langs)})", code="no_subtitle_stream",
                         n=num, have=len(project.subtitle_langs))
            elif kind == "angle" and num > 1 + max((len(t.angles) for t in project.titles),
                                                   default=0):
                # (a hint: the format has 9 angles; a title with fewer plays
                # its angle 1, as players do with an angle it does not have)
                most = 1 + max((len(t.angles) for t in project.titles), default=0)
                self.warn(f"{where}: no title has {num} angles (the most is {most}); a title "
                          "with fewer plays its first angle")
            elif kind == "playlist" and project.playlist(target) is None:
                self.err(where, f"no playlist with id {target!r}", code="no_playlist", id=target)
            elif kind in ("title", "chapter"):
                t = project.title(target)
                if t is None:
                    self.err(where, f"no title with id {target!r}", code="no_title", id=target)
                elif kind == "chapter":
                    if not allow_chapter:
                        self.err(where, "chapter actions are not allowed here")
                    elif num > len(t.chapters):
                        self.err(where, f"title {target!r} has only {len(t.chapters)} chapters",
                                 code="few_chapters", title=target, n=len(t.chapters))

        used = set()
        check("disc.first_play", project.disc.first_play)
        # a title (or playlist) played first that ends in stop leaves the disc
        # stopped after it, with its menus never shown (DECISIONS §174)
        kind, _, fid = project.disc.first_play.partition(":")
        first = (project.title(fid) if kind == "title" else
                 project.playlist(fid) if kind == "playlist" else None)
        if first is not None and first.end_action == "stop" and project.menus:
            self.warnings.append(
                f"disc.first_play: {kind} {fid!r} ends with stop, so the disc stops after it; "
                f"set its end action to a menu (end_action: \"menu:{project.menus[0].id}\")")
        if project.disc.layer_break:
            tid, ch = project.disc.layer_break
            t = project.title(tid)
            if project.disc.target != "DVD9":
                self.warnings.append("disc.layer_break is for a dual-layer disc (DVD9); ignored")
            elif t is None:
                self.err("disc.layer_break", f"no title with id {tid!r}", code="no_title", id=tid)
            elif not 1 <= ch <= len(t.chapters):
                self.err("disc.layer_break", f"title {tid!r} has {len(t.chapters)} chapters")
        if project.disc.title_key:
            check("disc.title_key", project.disc.title_key)
            if not project.menus and project.disc.title_key:
                self.warnings.append("disc.title_key needs at least one menu; ignored")
        for i, t in enumerate(project.titles):
            check(f"titles[{i}].end_action", t.end_action, allow_last=True, domain="title")
            if t.remote_menu and project.menu(t.remote_menu) is None:
                self.err(f"titles[{i}].remote_menu", f"no menu with id {t.remote_menu!r}",
                         code="no_menu", id=t.remote_menu)
            for j, b in enumerate(t.buttons):
                check(f"titles[{i}].buttons[{j}].action", b.action, allow_last=True,
                      domain="title")
        for m in project.menus:
            src = m.page_of or m.id
            where = f"menus[{user_menu_ids.index(src)}]" if src in user_menu_ids and not m.generated \
                else f"menu {m.id!r}"
            if m.return_to and project.menu(m.return_to) is None:
                self.err(f"{where}.return_to", f"no menu with id {m.return_to!r}",
                         code="no_menu", id=m.return_to)
            for j, b in enumerate(m.buttons):
                check(f"{where}.buttons[{j}].action", b.action, allow_resume=True, domain="menu")
                for key in ("audio", "subtitle"):
                    n = getattr(b, key)
                    if n is None:
                        continue
                    if parse_action(b.action)[0] in ("audio", "subtitle"):
                        self.err(f"{where}.buttons[{j}].{key}",
                                 "already a stream button: use the action alone")
                    elif n:
                        check(f"{where}.buttons[{j}].{key}", f"{key}:{n}")
                if b.override:
                    if parse_action(b.action)[0] not in ("title", "chapter"):
                        self.err(f"{where}.buttons[{j}].override",
                                 "an override needs a title:... or chapter:... action")
                    check(f"{where}.buttons[{j}].override", b.override, allow_last=True)
                if b.transition_effect:
                    if b.transition:
                        self.err(f"{where}.buttons[{j}].transition_effect",
                                 "a button has a link transition video or one made here "
                                 "(transition_effect), not both", code="transition_both")
                    elif parse_action(b.action)[0] not in TRANSITION_ACTIONS:
                        self.err(f"{where}.buttons[{j}].transition_effect",
                                 "a link transition needs a link to a menu, title, chapter, "
                                 "playlist or play all")
                if b.transition:
                    if parse_action(b.action)[0] not in TRANSITION_ACTIONS:
                        self.err(f"{where}.buttons[{j}].transition",
                                 "a link transition needs a link to a menu, title, chapter, "
                                 "playlist or play all")
                    elif is_image(b.transition):
                        self.err(f"{where}.buttons[{j}].transition",
                                 "a link transition is a video (a still picture cannot play)")
            if m.loop is not None:
                check(f"{where}.end_action", m.end_action, domain="menu")
        for i, pl in enumerate(project.playlists):
            check(f"playlists[{i}].end_action", pl.end_action, allow_last=True, domain="title")
            if not pl.items:
                self.err(f"playlists[{i}].items", "a playlist needs at least one item",
                         code="playlist_empty")
            for j, it in enumerate(pl.items):
                t = project.title(it.title_id)
                if t is None:
                    self.err(f"playlists[{i}].items[{j}]", f"no title with id {it.title_id!r}",
                             code="no_title", id=it.title_id)
                    continue
                n = len(t.chapters)
                last = it.last or n
                if not it.first <= last <= n:
                    self.err(f"playlists[{i}].items[{j}]",
                             f"title {t.id!r} has chapters 1-{n}; {it.first}-{last} is not a range "
                             "of them")
                elif it.last == n:
                    it.last = None          # to the end: the title's own end
        if project.titles:
            from . import author
            if project.uses_resume and author.resume_reg(project) is None:
                self.err("menus", "a resume button needs one free player register, and "
                                  "this disc uses them all (fewer menus that remember "
                                  "their last button would free one)")
            if project.titleset_count > 1 and not project.menus and author.end_chapters(project):
                self.err("titles", "on a disc with several titlesets, an end action that goes "
                                   "to a chapter needs a menu (its route goes through the "
                                   "disc's title menu)")
            if project.entry_buttons and author.entry_reg(project) is None:
                self.err("menus", "links to a menu button need one free player register, "
                                  "and this disc uses them all (fewer menus that remember "
                                  "their last button would free one)")
            if project.uses_last_menu and author.last_menu_reg(project) is None:
                self.err("menus", "returning to the last menu needs one free player register, "
                                  "and this disc uses them all (fewer menus that remember "
                                  "their last button would free one)")
            if project.scripts:
                try:
                    author.script_registers(project)
                except ValueError as e:
                    self.err("scripts", str(e))
            if project.overrides and author.override_reg(project) is None:
                self.err("menus", "end-action overrides need one free player register, and "
                                  "this disc uses them all (fewer menus that remember "
                                  "their last button would free one)")
        for sid in project.scripts:
            if sid not in used:
                self.warnings.append(f"scripts.{sid} is not run by any button, time-out or end "
                                     "action")
        for kind, attr in (("audio", "audio_tracks"), ("subtitle", "subtitles")):
            seen = {}
            for i, t in enumerate(project.titles):
                for j, tr in enumerate(getattr(t, attr)):
                    if tr.lang and seen.setdefault(j, tr.lang) != tr.lang:
                        self.err(f"titles[{i}].{attr}[{j}].lang",
                                 f"{kind} stream {j + 1} is {seen[j]!r} in another title; "
                                 "stream languages are shared by all titles on the disc")

