"""Chapter lists as files: read one into a title, write a title's out
(DECISIONS §249).

Three common forms, as other video tools write them:

* ``text``: a line a chapter, ``HH:MM:SS.mmm`` and its name after a space
  (``00:12:30.000 Act 2``); ``MM:SS`` and ``SS`` are read too, a comma before
  the fraction as well, and blank lines and lines starting with ``#`` are
  skipped.
* ``ogm``: the chapter text of OGM and Matroska tools, a pair of lines a
  chapter: ``CHAPTER01=00:00:00.000`` and ``CHAPTER01NAME=Opening``.
* ``xml``: Matroska chapter XML (``<Chapters><EditionEntry><ChapterAtom>``
  with ``ChapterTimeStart`` and ``ChapterDisplay/ChapterString``). The
  default edition is read (else the first); its top-level atoms are the
  chapters, hidden or disabled ones left out.

A time read is a time of the title, as a chapter typed by hand is: the
build puts the chapter at the first frame starting at or after it
(project.frame_at). A file holds times finer than the project keeps
(milliseconds) or than a frame; `keep_frame` rounds a time to the
millisecond that starts the same frame, so a list read and written again
puts every chapter on the frame it had.
"""

import math
import re
import xml.etree.ElementTree as ET

from .errors import OncemoreError
from .project import frame_at, parse_time

FORMATS = ("text", "ogm", "xml")
EXT = {"text": ".txt", "ogm": ".txt", "xml": ".xml"}


def decode(raw):
    """The text of a chapter file's bytes: UTF-8 (with or without a BOM),
    UTF-16 with a BOM, else Shift_JIS (cp932) as Japanese Windows tools write."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            # (a lone surrogate, an odd byte at the end: broken UTF-16; §405)
            raise OncemoreError("the chapter file is not UTF-8, UTF-16 or Shift_JIS text",
                                code="chapter_file_text") from None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("cp932")
    except UnicodeDecodeError:
        raise OncemoreError("the chapter file is not UTF-8, UTF-16 or Shift_JIS text",
                            code="chapter_file_text") from None


def detect(text):
    """The form of a chapter file's text: xml, ogm or text."""
    head = text.lstrip("\ufeff \t\r\n")
    if head.startswith("<"):
        return "xml"
    if re.search(r"^\s*CHAPTER\d+\s*=", text, re.M | re.I):
        return "ogm"
    return "text"


def _time(s, where):
    s = s.strip().replace(",", ".")
    try:
        return parse_time(s)
    except ValueError:
        raise OncemoreError(f"{where}: {s!r} is not a time (HH:MM:SS.mmm)",
                            code="chapter_file_time", params={"where": where, "value": s}) from None


def _text(text):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"(\S+)(?:\s+(.*))?$", line)
        t = _time(m.group(1), f"line {n}")
        out.append((t, (m.group(2) or "").strip() or None))
    return out


def _ogm(text):
    times, names = {}, {}
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        m = re.match(r"CHAPTER(\d+)(NAME)?\s*=(.*)$", line, re.I)
        if not m:
            raise OncemoreError(f"line {n}: not CHAPTERnn= or CHAPTERnnNAME=",
                                code="chapter_file_line", params={"where": f"line {n}"})
        k = int(m.group(1))
        if m.group(2):
            names[k] = m.group(3).strip() or None
        else:
            times[k] = _time(m.group(3), f"line {n}")
    missing = sorted(set(names) - set(times))
    if missing:
        raise OncemoreError(f"CHAPTER{missing[0]:02d}NAME has no CHAPTER{missing[0]:02d} time",
                            code="chapter_file_line", params={"where": f"CHAPTER{missing[0]:02d}NAME"})
    return [(times[k], names.get(k)) for k in sorted(times)]


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _child(el, name):
    return next((c for c in el if _local(c.tag) == name), None)


def _xml(text):
    # (no DTD: entities are never expanded from a file someone sent)
    if re.search(r"<!(DOCTYPE|ENTITY)", text, re.I):
        raise OncemoreError("the chapter XML has a DOCTYPE; Matroska chapter XML needs none",
                            code="chapter_file_xml", params={"why": "DOCTYPE"})
    try:
        root = ET.fromstring(text.lstrip("\ufeff"))
    except ET.ParseError as e:
        raise OncemoreError(f"the chapter XML cannot be read: {e}", code="chapter_file_xml",
                            params={"why": str(e)}) from None
    editions = [e for e in root.iter() if _local(e.tag) == "EditionEntry"]
    if not editions:
        raise OncemoreError("the XML has no <EditionEntry>: not Matroska chapters",
                            code="chapter_file_xml", params={"why": "no EditionEntry"})
    flag = lambda el, name: (_child(el, name).text or "").strip() if _child(el, name) is not None else None  # noqa: E731
    edition = next((e for e in editions if flag(e, "EditionFlagDefault") == "1"), editions[0])
    out = []
    for k, atom in enumerate((a for a in edition if _local(a.tag) == "ChapterAtom"), 1):
        if flag(atom, "ChapterFlagHidden") == "1" or flag(atom, "ChapterFlagEnabled") == "0":
            continue
        start = flag(atom, "ChapterTimeStart")
        if start is None:
            raise OncemoreError(f"chapter {k} has no <ChapterTimeStart>", code="chapter_file_xml",
                                params={"why": f"chapter {k}: no ChapterTimeStart"})
        display = _child(atom, "ChapterDisplay")
        name = flag(display, "ChapterString") if display is not None else None
        out.append((_time(start, f"chapter {k}"), name or None))
    return out


def parse(text, fmt=None):
    """[(seconds, name or None)] in time order from a chapter file's text,
    and its form. The same time twice is one chapter (the first name);
    a list that does not start at 0 is given a chapter there, with no name
    (the title always starts one)."""
    fmt = fmt or detect(text)
    if fmt not in FORMATS:
        raise OncemoreError(f"unknown chapter file form {fmt!r} (text, ogm or xml)")
    found = {"text": _text, "ogm": _ogm, "xml": _xml}[fmt](text)
    out = []
    for t, n in sorted(found, key=lambda x: x[0]):
        if out and abs(out[-1][0] - t) < 1e-9:
            continue
        out.append((t, n))
    if not out:
        raise OncemoreError("the chapter file has no chapters", code="chapter_file_empty")
    if out[0][0] > 0:
        out.insert(0, (0.0, None))
    return out, fmt


def keep_frame(t, fps):
    """`t` rounded to the millisecond, but to the millisecond on the other
    side when the nearest one would start another frame: the time the
    project keeps (milliseconds) for a chapter at `t`, on the same frame."""
    if t <= 0:
        return 0.0
    want = frame_at(t, fps)
    near = round(t * 1000)
    for ms in (near, math.floor(t * 1000), math.ceil(t * 1000)):
        if frame_at(ms / 1000, fps) == want:
            return ms / 1000
    return near / 1000        # (not reached: a frame lasts longer than 2 ms)


def clock(t, digits=3):
    """Seconds -> HH:MM:SS.fff (`digits` after the point)."""
    unit = 10 ** digits
    n = round(t * unit)
    s, f = divmod(n, unit)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}" + (f".{f:0{digits}d}" if digits else "")


def write(chapters, fmt="text"):
    """The text of a chapter file from [(seconds, name or None)]; times as
    the project keeps them (milliseconds; Matroska's nanoseconds are the
    same time)."""
    if fmt not in FORMATS:
        raise OncemoreError(f"unknown chapter file form {fmt!r} (text, ogm or xml)")
    if fmt == "text":
        return "".join(f"{clock(t)}{' ' + n if n else ''}\n" for t, n in chapters)
    if fmt == "ogm":
        return "".join(f"CHAPTER{k:02d}={clock(t)}\nCHAPTER{k:02d}NAME={n or ''}\n"
                       for k, (t, n) in enumerate(chapters, 1))
    root = ET.Element("Chapters")
    ed = ET.SubElement(root, "EditionEntry")
    ET.SubElement(ed, "EditionFlagDefault").text = "1"
    for t, n in chapters:
        atom = ET.SubElement(ed, "ChapterAtom")
        ET.SubElement(atom, "ChapterTimeStart").text = clock(t, 9)
        if n:
            d = ET.SubElement(atom, "ChapterDisplay")
            ET.SubElement(d, "ChapterString").text = n
    ET.indent(root)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            + ET.tostring(root, encoding="unicode") + "\n")


def fps_of(project, title):
    """The frame rate the title's chapters are put on frames at, in the
    project's authoring mode (a Blu-ray at 720p doubles 25 and 29.97)."""
    from .project import title_fps
    fps = title_fps(title, project.disc)
    if project.disc.format == "bluray":
        from .bluray import bd_fps
        fps = bd_fps(fps, project.disc)
    return fps


def entries(chapters, fps):
    """The project's chapter entries ("HH:MM:SS.mmm", or {time, name}) of
    [(seconds, name)], each time kept on its frame (keep_frame)."""
    out = []
    for t, n in chapters:
        c = clock(keep_frame(t, fps))
        out.append({"time": c, "name": n} if n else c)
    return out
