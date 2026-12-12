"""Closed captions (line 21, CEA-608) on a DVD: dvdcc (DECISIONS §107),
copied into oncemore/_vendor/dvdcc from its PyPI release, with its errors
raised as oncemore's.

* `load`: the captions of a .scc file, or of subtitles (SubRip, WebVTT,
  ASS / SSA, a text script) sent as pop-on captions. Returns (schedule,
  notes). A picture in an image script carries no text: it is named in a
  note (DECISIONS §217), where dvdcc 0.2.1 leaves it out without one.
* `inject_file`: writes a schedule into an MPEG-2 video stream, in place.

Captions are NTSC only (line 21 of a 525-line picture), on 29.97 fps
video, field 1 (CC1).
"""

import os

from ._vendor.dvdcc import captions, subtitles
from ._vendor.dvdcc.errors import CaptionError
from .errors import ProjectError


def load(path, offset=0.0, position="bottom", standard="NTSC"):
    try:
        if path.lower().endswith(".scc"):
            return captions.load(path, offset, position, standard)
        # (what dvdcc's load does for subtitles, with the pictures named)
        cues = subtitles.shifted(subtitles.load_subtitles(path, standard), offset)
        schedule, notes = captions.from_cues(cues, position)
    except CaptionError as e:
        raise ProjectError(e.message) from e
    pictures = [f"cue {n} at {_clock(c.start)}: is a picture "
                f"({os.path.basename(c.image)}); captions are text: left out"
                for n, c in enumerate(cues, 1) if c.image]
    return schedule, pictures + notes


def _clock(t):
    ms = round(t * 1000)
    return f"{ms // 3_600_000:02d}:{ms // 60_000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


def inject_file(path, schedule):
    return captions.inject_file(path, schedule)
