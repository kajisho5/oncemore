"""Chapters where a recording falls silent, named from a list, with a menu
of the names: a stage show filmed in one take, where each act starts after
a pause (DECISIONS §144).

ffmpeg's silencedetect filter gives each stretch quieter than `noise` dB
for at least `seconds`. The first act starts at the recording's start (a
chapter is always there), and each next act where a silence ends, a little
before it (`preroll`); a silence at either end of the recording starts no
act. The number of acts found must equal the number of names:
when it does not, nothing is guessed; the error lists the silences found,
so the threshold or the list can be put right.
"""

import re
import subprocess

from . import tools
from .errors import OncemoreError

_START = re.compile(r"silence_start:\s*(-?[0-9.]+)")
_END = re.compile(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)")
_DURATION = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")

PER_PAGE = 12          # two columns of six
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


def plan(path, names, seconds=5.0, noise=-40.0, preroll=1.0):
    """{"chapters", "names", "silences", "duration"} for `names`, or an
    OncemoreError listing the silences when their number does not fit."""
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
