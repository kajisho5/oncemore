"""Still menus: background + burned-in labels (ffmpeg drawtext), button
highlights as 2-bit subpictures (written to the disc by vtskit), and preview
images.

Coordinates in the project are DVD storage pixels (720 x 480/576). DVD pixels
are not square, so we draw everything on a square-pixel "display" canvas
(e.g. 854x480 for NTSC 16:9) and squeeze it to 720 wide at the end. That keeps
text and thumbnails correctly proportioned on screen.

Button rectangles come from where the label pixels actually land: each label
is rendered alone with the same filter chain, read back as raw 8-bit gray and
scanned for its bounding box and glyph mask.
"""

import glob
import math
import json
import os
import re
import shutil
import struct
import subprocess
import unicodedata
from dataclasses import dataclass, field
from xml.sax.saxutils import quoteattr

from . import clips, encode, fontcheck, fontfaces, navigation, png4, pulldown, tools, typeset
from .errors import OncemoreError, ProjectError, ToolFailedError
from .project import slide_at, source_at

# Font search order. Japanese-capable fonts first so labels can be Japanese.
_MAC_FONT_DIRS = ("/System/Library/Fonts", "/Library/Fonts",
                  os.path.expanduser("~/Library/Fonts"))
_MAC_FONT_NAMES = (
    "ヒラギノ角ゴシック W6.ttc", "ヒラギノ角ゴシック W5.ttc", "ヒラギノ角ゴシック W4.ttc",
    "ヒラギノ角ゴシック W3.ttc", "Hiragino Sans GB.ttc", "ヒラギノ丸ゴ ProN W4.ttc",
)
_NOTO_GLOBS = (
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/**/NotoSansCJK*-Bold.tt[cf]",
    "/usr/share/fonts/**/NotoSansCJK*.tt[cf]",
    "/usr/share/fonts/**/NotoSansJP-*.[ot]tf",
    os.path.expanduser("~/Library/Fonts/NotoSansCJK*.tt[cf]"),
    os.path.expanduser("~/Library/Fonts/NotoSansJP*.[ot]tf"),
    "/opt/homebrew/share/fonts/**/NotoSansCJK*.tt[cf]",
)
_FALLBACK_GLOBS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/**/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/**/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
)


def _font_candidates():
    """Auto-detection order, as paths (may contain duplicates)."""
    for d in _MAC_FONT_DIRS:
        try:
            names = {unicodedata.normalize("NFC", n): n for n in os.listdir(d)}
        except OSError:
            continue
        for want in _MAC_FONT_NAMES:
            real = names.get(unicodedata.normalize("NFC", want))
            if real:
                yield os.path.join(d, real)
    for pattern in _NOTO_GLOBS + _FALLBACK_GLOBS:
        yield from sorted(glob.glob(pattern, recursive=True))
    fc = shutil.which("fc-match")
    if fc:
        for q in ("Noto Sans CJK JP:bold", "sans-serif:bold"):
            try:
                p = subprocess.run([fc, "-f", "%{file}", q], capture_output=True, text=True,
                                   timeout=20).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                p = ""
            if p and os.path.isfile(p):
                yield p


def _missing(path, text):
    """Characters of `text` the font lacks; None if the font cannot be inspected."""
    try:
        return fontcheck.missing(path, text)
    except (OSError, fontcheck.FontError, struct.error):
        return None


def _quote_chars(chars, limit=12):
    shown = " ".join(chars[:limit])
    return shown + (f" (+{len(chars) - limit} more)" if len(chars) > limit else "")


def find_font(explicit=None, text=""):
    """Path of the font used for menu text.

    drawtext has no glyph fallback (missing characters become empty boxes and
    ffmpeg still succeeds), so the chosen font must cover every character of
    `text`. An explicit font that does not is an error; auto-detection picks
    the first candidate that covers everything.
    """
    explicit = explicit or (os.environ.get("ONCEMORE_FONT") or None)
    if explicit:
        if not os.path.isfile(explicit):
            raise OncemoreError(f"font not found: {explicit}", code="font_not_found",
                                params={"font": os.path.basename(explicit)})
        lack = _missing(explicit, text)
        if lack:
            e = OncemoreError(
                f"font {explicit} has no glyphs for: {_quote_chars(lack)}",
                hint="drawtext would draw them as empty boxes. Choose a font that covers "
                     "these characters (disc.font or ONCEMORE_FONT).", code="font_lacks",
                params={"font": os.path.basename(explicit), "chars": _quote_chars(lack)})
            e.chars = lack
            raise e
        return explicit
    seen = set()
    best = None  # (number of missing chars, path)
    for path in _font_candidates():
        if path in seen:
            continue
        seen.add(path)
        lack = _missing(path, text)
        if lack == []:
            return path
        if lack is not None and (best is None or len(lack) < len(best[0])):
            best = (lack, path)
    if best is None:
        raise OncemoreError("no usable font found for menu text",
                            hint="Set disc.font in the project, or ONCEMORE_FONT, to a "
                                 ".ttf/.otf/.ttc file.", code="no_font")
    e = OncemoreError(
        f"no installed font can draw: {_quote_chars(best[0])} (closest: {best[1]})",
        hint="Install a font that covers them (for Japanese: Noto Sans CJK, e.g. "
             "'sudo apt-get install fonts-noto-cjk') or set disc.font. Emoji are not "
             "supported by drawtext.", code="no_font_draws",
        params={"chars": _quote_chars(best[0])})
    e.chars = best[0]
    raise e


def _emoji(c):
    """An emoji, or a part of one (a skin tone, the joiner, the emoji
    variation selector, a keycap): what no menu font draws (§359)."""
    return unicodedata.category(c) in ("So", "Sk") or c in "\u200d\ufe0f\u20e3"


def _places(project, chars, cue_text=""):
    """Where the menus draw a character of `chars` with the disc's font:
    the project's field (a title's name, a chapter's name) for what a
    chapter menu draws, the menu and its text or button otherwise (§359)."""
    def has(s):
        return bool(s) and any(c in s for c in chars)

    titles = {t.id: (i, t) for i, t in enumerate(project.titles)}
    out = []
    for m in project.menus:
        tid = next((b.action.split(":")[1] for b in m.buttons
                    if m.generated and (b.action or "").startswith("chapter:")), None)
        i, t = titles.get(tid, (None, None))
        for x in m.texts:
            if x.font or not has(x.text):
                continue
            if t is not None:
                out.append(f"titles[{i}].name (the heading of its chapter menu)" if has(t.name)
                           else f"titles[{i}].auto_chapter_menu.title")
            else:
                out.append(f"menu {m.page_of or m.id!r}: text {_short(x.text)}")
        for b in m.buttons:
            if b.image or b.font or not has(b.label):
                continue
            if t is not None:
                n = int(b.id[2:]) if b.id[2:].isdigit() else 0
                name = t.chapter_names[n - 1] if 0 < n <= len(t.chapter_names) else None
                out.append(f"titles[{i}].chapters: the name of chapter {n}" if has(name)
                           else f"titles[{i}].auto_chapter_menu.label_format" if n
                           else f"titles[{i}].auto_chapter_menu.{b.id}_label")
            else:
                out.append(f"menu {m.page_of or m.id!r}: button {b.id!r} "
                           f"({_short(b.label)})")
    if has(cue_text):
        out.append("the subtitles")
    return list(dict.fromkeys(out))


def _short(text, n=30):
    text = " ".join(text.split())
    return repr(text if len(text) <= n else text[:n - 1] + "…")


def disc_font(project, text=None, cue_text=""):
    """The disc's menu font (find_font) for the menus' text (and `cue_text`,
    subtitles drawn with it); one that cannot be found says where the
    characters it lacks are, and that emoji are to be taken out (§359)."""
    text = menu_text(project) if text is None else text
    try:
        return find_font(project.disc.font, text + cue_text)
    except OncemoreError as e:
        chars = getattr(e, "chars", None)
        if not chars or e.code not in ("no_font_draws", "font_lacks"):
            raise
        where = "; ".join(_places(project, chars, cue_text))
        at = f" in {where}" if where else ""
        if all(_emoji(c) for c in chars):
            raise OncemoreError(
                f"the menu font cannot draw emoji: {_quote_chars(chars)}{at}",
                hint="Take the emoji out: menu text is drawn with one font (drawtext), "
                     "and no font draws emoji.", code="menu_emoji",
                params={"chars": _quote_chars(chars), "where": where}) from None
        raise OncemoreError(e.message + at, hint=e.hint, code=e.code,
                            params=dict(e.params, where=where)) from None


def face_of(path, el):
    """The font file a text or button is drawn with: the bold and/or italic
    face of `path`'s family when it asks for one."""
    bold, italic = bool(getattr(el, "bold", False)), bool(getattr(el, "italic", False))
    if not (bold or italic):
        return path
    try:
        found = fontfaces.face(path, bold, italic)
        family = fontfaces.font(path).family
    except (OSError, fontfaces.FontError) as e:
        raise OncemoreError(f"cannot read the font {os.path.basename(path)}: {e}")
    if not found:
        style = " ".join(w for w, on in (("bold", bold), ("italic", italic)) if on)
        raise OncemoreError(
            f"the font family {family!r} has no {style} face",
            hint=f"Put the {style} font file of {family} next to "
                 f"{os.path.basename(path)} (or install it), or turn {style} off.")
    return found


def check_element_fonts(project, font=None):
    """Texts and buttons with their own font: that font must exist and cover
    their characters (drawtext has no fallback); bold and italic ones need
    that face of their family (`font`: the disc's font)."""
    for m in project.menus:
        for el in list(m.texts) + [b for b in m.buttons if not b.image]:
            text = el.text if hasattr(el, "text") else el.label
            if el.font:
                if not os.path.isfile(el.font):
                    raise OncemoreError(f"menu {m.id!r}: font not found: {el.font}",
                                        code="font_not_found",
                                        params={"font": os.path.basename(el.font)})
                lack = _missing(el.font, text)
                if lack:
                    raise OncemoreError(f"menu {m.id!r}: font {os.path.basename(el.font)} has "
                                        f"no glyphs for: {_quote_chars(lack)}",
                                        hint="Pick a font that covers these characters.",
                                        code="font_lacks",
                                        params={"font": os.path.basename(el.font),
                                                "chars": _quote_chars(lack)})
            path = el.font or font
            if path and (el.bold or el.italic):
                try:
                    face = face_of(path, el)
                except OncemoreError as e:
                    raise OncemoreError(f"menu {m.id!r}: {e}", hint=e.hint) from None
                lack = _missing(face, text)
                if lack:
                    raise OncemoreError(f"menu {m.id!r}: font {os.path.basename(face)} has "
                                        f"no glyphs for: {_quote_chars(lack)}",
                                        hint="Pick a font that covers these characters.",
                                        code="font_lacks",
                                        params={"font": os.path.basename(face),
                                                "chars": _quote_chars(lack)})


def drawtext_probe():
    """Render one frame with drawtext for real. Some builds list the filter
    in `-filters` but cannot draw (no font backend, or a crash)."""
    ffmpeg = tools.find("ffmpeg")
    if not ffmpeg or not tools.has_drawtext():
        return {"ok": False, "detail": "drawtext filter not available"}
    try:
        font = find_font(text="Ag")
    except OncemoreError as e:
        return {"ok": False, "detail": e.message}
    import tempfile
    with tempfile.TemporaryDirectory(prefix="oncemore-doctor-") as d:
        link = os.path.join(d, "font" + (os.path.splitext(font)[1] or ".ttf"))
        try:
            os.symlink(font, link)
        except OSError:
            shutil.copyfile(font, link)
        with open(os.path.join(d, "t.txt"), "w") as f:
            f.write("Ag")
        cmd = [ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
               "color=c=black:s=64x32:d=1", "-vf",
               f"drawtext=fontfile={os.path.basename(link)}:textfile=t.txt:fontsize=24:"
               "fontcolor=white:x=2:y=2,format=gray", "-frames:v", "1", "-f", "rawvideo",
               "pipe:1"]
        try:
            p = subprocess.run(cmd, cwd=d, capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            return {"ok": False, "detail": str(e), "font": font}
    if p.returncode != 0 or not any(b > 128 for b in p.stdout):
        return {"ok": False, "font": font,
                "detail": tools.tail(p.stderr.decode("utf-8", "replace"), 3) or "nothing drawn"}
    return {"ok": True, "font": font}


def link_font(src, directory):
    """Make `src` available as font.<ext> inside `directory`; return that name."""
    ext = os.path.splitext(src)[1].lower() or ".ttf"
    link = os.path.join(directory, "font" + ext)
    if os.path.lexists(link):
        os.remove(link)
    try:
        os.symlink(src, link)
    except OSError:
        shutil.copyfile(src, link)
    return os.path.basename(link)


# the longest a DVD menu plays before it repeats (30 minutes: a medley as
# its music; DECISIONS §181): every DVD menu goes in one file under 1 GiB.
# A Blu-ray's menus have no such file and no longest (DECISIONS §317).
MAX_MENU_SECONDS = 1800.0
STILL_SECONDS = 1.0     # a DVD still menu's clip: its last picture is held (§213)


def menu_seconds(menu, probe, longest=MAX_MENU_SECONDS):
    """Loop length of a menu: explicit, else the video / music length
    (from 1 s, at most `longest`: MAX_MENU_SECONDS on a DVD, None for no
    longest on a Blu-ray), else 5 s. `probe` is a callable path -> probe
    dict."""
    if menu.duration:
        return float(menu.duration)
    for path in (menu.background_video, menu.audio):
        if path:
            d = probe(path).get("duration")
            if d:
                d = max(d, 1.0)
                return d if longest is None else min(d, longest)
    return 5.0


def fade_out_filters(menu, dur):
    """The picture's and the sound's fade-out at the end of a menu `dur`
    seconds long: (video filter + ",", "," + audio filter)."""
    d = min(menu.fade_out, dur)
    st = max(0.0, dur - d)
    return (f"fade=t=out:st={st:.3f}:d={d:.3f},", f",afade=t=out:st={st:.3f}:d={d:.3f}")


def menu_text(project):
    """All text drawn on the project's menus."""
    parts = []
    for m in project.menus:
        parts += [t.text for t in m.texts if not t.font] + \
            [b.label for b in m.buttons if not b.image and not b.font]
    return "".join(parts)


# --------------------------------------------------------------------------

@dataclass
class ButtonGeom:
    id: str
    rect: tuple            # (x0, y0, x1, y1) storage pixels, y0/y1 even
    shape: list            # list of Mask objects + rects drawn in highlight colour
    action: str
    nav: dict = field(default_factory=dict)
    auto: bool = False     # auto-activate: runs as soon as it is selected
    stroke: int = 3        # pixels of the frame: how thick its lines are (menu.highlight_width)


@dataclass
class MenuAssets:
    menu_id: str
    base_png: str
    highlight_png: str
    select_png: str
    buttons: list          # ButtonGeom in DVD button order
    buttons_json: str = None   # the buttons' areas, keys and actions, as written (a record)
    mpg: str = None
    normal_png: str = None  # the buttons while not selected (menu.normal_color)
    intro_mpg: str = None   # buttons_at_loop: the part before the loop point, no buttons


def display_width(disc):
    """Square-pixel width of the frame (854 for NTSC 16:9, 640 for NTSC 4:3, ...)."""
    return int(round(disc.height * disc.dar / 2.0)) * 2


def animated(menu):
    """Whether something on the menu comes in (an `animate`)."""
    return any(x.animate for x in list(menu.images) + list(menu.texts))


def held_picture(menu):
    """Whether a menu is encoded as a short clip whose last picture the
    player holds (STILL_SECONDS): `still` with nothing that moves or sounds
    (§213). A still menu with a video, music, a fade-in or animation is
    encoded whole, plays once and is held at its end (§219)."""
    return bool(menu.still and not (menu.background_video or menu.audio or menu.fade_in
                                    or menu.fade_out or animated(menu)))


def _progress(a, t="t"):
    """An ffmpeg expression of the time `t`: 0 before an animation, 1 after,
    linear between (used inside quotes, so its commas need no escape)."""
    return f"clip(({t}-{a.start:.3f})/{a.duration:.3f},0,1)"


def _keyed(keys, i, k=1.0):
    """An ffmpeg expression of t for value `i` of key frames ((t, dx, dy,
    opacity), ...) times `k`: the first key's value before it, the last's
    after it, linear between (§247; inside quotes, so commas need no escape)."""
    expr = f"{round(keys[-1][i] * k)}"
    for a, b in reversed(list(zip(keys, keys[1:]))):
        v0, v1 = round(a[i] * k), round(b[i] * k)
        expr = (f"if(lt(t,{b[0]:.3f}),{v0}+({v1 - v0})*clip((t-{a[0]:.3f})/"
                f"{b[0] - a[0]:.3f},0,1),{expr})")
    return expr


def key_opacity(keys, t):
    """The opacity key frames give at time t (linear between them)."""
    if t <= keys[0][0]:
        return keys[0][3]
    for a, b in zip(keys, keys[1:]):
        if t <= b[0]:
            return a[3] + (b[3] - a[3]) * (t - a[0]) / (b[0] - a[0])
    return keys[-1][3]


def _growing(a):
    """geq drawing a picture at its box's size times the animation's scale
    (growing to 1), about the box's centre, clear around it (scale cannot
    change a frame's size as it goes, so the box stays and the picture is
    drawn smaller in it)."""
    s = f"({a.scale:.4f}+(1-{a.scale:.4f})*{_progress(a, 'T')})"
    sx, sy = f"((X-W/2)/{s}+W/2)", f"((Y-H/2)/{s}+H/2)"
    inside = f"between({sx},0,W-1)*between({sy},0,H-1)"
    return (f"geq=r='r({sx},{sy})':g='g({sx},{sy})':b='b({sx},{sy})':"
            f"a='if({inside},alpha({sx},{sy}),0)'")


def mask_filter(mask, w, h):
    """ffmpeg filters cutting a w x h picture to a shape: "rounded" (corners
    of 15 % of its shorter side) or "ellipse" (the ellipse in its box); the
    rest becomes transparent. "" for none or "rectangle"."""
    if mask == "ellipse":
        inside = "lte(pow((X-W/2+0.5)/(W/2),2)+pow((Y-H/2+0.5)/(H/2),2),1)"
    elif mask == "rounded":
        r = max(1, round(min(w, h) * 0.15))
        inside = (f"lte(hypot(max(abs(X-W/2+0.5)-(W/2-{r}),0),"
                  f"max(abs(Y-H/2+0.5)-(H/2-{r}),0)),{r})")
    else:
        return ""
    return f"format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='if({inside},alpha(X,Y),0)'"


def adjust_filter(a, sep=""):
    """ffmpeg filters for a project.Adjust (crop, then brightness, contrast
    and saturation with eq, which keeps a picture's transparency), followed
    by `sep`; "" when there is nothing to do."""
    if a is None:
        return ""
    parts = []
    if a.crop:
        x, y, w, h = a.crop
        parts.append(f"crop=iw*{w:.4f}:ih*{h:.4f}:iw*{x:.4f}:ih*{y:.4f}")
    if (a.brightness, a.contrast, a.saturation) != (0, 1, 1):
        parts.append(f"eq=brightness={a.brightness:.3f}:contrast={a.contrast:.3f}:"
                     f"saturation={a.saturation:.3f}")
    return ",".join(parts) + sep if parts else ""


def _hex(color):
    r, g, b, a = png4.parse_color(color)
    return f"0x{r:02X}{g:02X}{b:02X}@{a / 255:.3f}"


def _ink_rows(gray, width, threshold=110):
    """The rows of a gray frame with any pixel lit."""
    rows = len(gray) // width
    return [r for r in range(rows) if max(gray[r * width:(r + 1) * width]) > threshold]


def _top_row(gray, width):
    rows = _ink_rows(gray, width)
    return rows[0] if rows else None


class MenuBuilder:
    def __init__(self, project, work, reporter=None, font=None):
        self.project = project
        self.font_path = font
        self.disc = project.disc
        self.work = os.path.join(work, "menus")
        self.logs = os.path.join(work, "logs")
        os.makedirs(self.work, exist_ok=True)
        self.reporter = reporter
        self.ffmpeg = tools.find("ffmpeg")
        self.dw = display_width(self.disc)
        self.sx = self.dw / self.disc.width  # storage -> display x factor
        self._font_link = None
        self.font_source = None    # the disc's font file, once linked
        self._font_links = {}      # own fonts of elements: path -> linked name
        self._probe_cache = {}
        self._glyphs = {}          # rendered texts: their glyph masks
        self._metrics = {}         # texts drawn a character at a time: (ascent, line pitch)
        self._align_warned = False
        # (how long a menu taken from its music or video plays at most: a
        # DVD's 1800 s; the Blu-ray menus set None, they have no longest; §317)
        self.longest = MAX_MENU_SECONDS

    # -- font ------------------------------------------------------------------
    def font(self):
        """Font copied/linked into the work dir under an ASCII name, so the
        filter graph never has to escape spaces or Japanese characters."""
        if self._font_link is None:
            src = self.font_path or disc_font(self.project)
            ext = os.path.splitext(src)[1].lower() or ".ttf"
            link = os.path.join(self.work, "font" + ext)
            if os.path.lexists(link):
                os.remove(link)
            try:
                os.symlink(src, link)
            except OSError:
                shutil.copyfile(src, link)
            self._font_link = os.path.basename(link)
            self.font_source = src
        return self._font_link

    def _textfile(self, name, text):
        path = os.path.join(self.work, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return name

    def face_path(self, el=None):
        """The font file a text or button is drawn with (its own font or the
        disc's, in the face it asks for)."""
        own = getattr(el, "font", None)
        if not own:
            self.font()
        return face_of(own or self.font_source, el)

    def font_for(self, el=None):
        """Linked font name for a text/button (its own font, or the disc's)."""
        path = self.face_path(el)
        if path == self.font_source and not getattr(el, "font", None):
            return self.font()
        if path not in self._font_links:
            ext = os.path.splitext(path)[1].lower() or ".ttf"
            link = os.path.join(self.work, f"font{len(self._font_links) + 1}{ext}")
            if os.path.lexists(link):
                os.remove(link)
            try:
                os.symlink(path, link)
            except OSError:
                shutil.copyfile(path, link)
            self._font_links[path] = os.path.basename(link)
        return self._font_links[path]

    @staticmethod
    def _dressing(el, style):
        f = ""
        if style and getattr(el, "outline", None):
            f += f":borderw={el.outline_width}:bordercolor={_hex(el.outline)}"
        if style and getattr(el, "shadow", None):
            f += (f":shadowx={el.shadow_offset}:shadowy={el.shadow_offset}"
                  f":shadowcolor={_hex(el.shadow)}")
        return f

    def _drawtext(self, textfile, x, y, size, color, el=None, style=True):
        # x/y are storage pixels; the canvas is display pixels
        textfile = self._wrapped(textfile, size, el)
        if getattr(el, "vertical", False):
            f = self._vertical(textfile, x, y, size, color, el, style)
        elif getattr(el, "letter_spacing", 0) or getattr(el, "kerning", True) is False:
            f = self._spaced(textfile, x, y, size, color, el, style)
        else:
            f = self._plain(textfile, x, y, size, color, el, style)
        return f + self._lines(textfile, x, y, size, color, el)

    def _font_of(self, el, text):
        try:
            return fontfaces.font(self.face_path(el))
        except (OSError, fontfaces.FontError) as e:
            raise OncemoreError(f"cannot read the font for {text[:20]!r}: {e}")

    @staticmethod
    def _read(textfile_path):
        with open(textfile_path, encoding="utf-8") as fh:
            return fh.read()

    def _wrapped(self, textfile, size, el):
        """The text file with its lines broken to fit the text's box: its
        width (storage pixels) across, or its height down when vertical."""
        vertical = getattr(el, "vertical", False)
        box = getattr(el, "height" if vertical else "width", None)
        if not box:
            return textfile
        text = self._read(os.path.join(self.work, textfile))
        spacing = getattr(el, "letter_spacing", 0)
        if vertical:
            measure = lambda s: len(s) * (size + spacing) - spacing
            limit = box
        else:
            font, kerning = self._font_of(el, text), getattr(el, "kerning", True)
            measure = lambda s: font.offsets(s, size, spacing, kerning)[1]
            limit = box * self.sx
        return self._textfile(os.path.splitext(textfile)[0] + ".wrapped.txt",
                              typeset.wrap(text, measure, limit))

    def _vertical(self, textfile, x, y, size, color, el, style):
        """Vertical text: each line a column, the first on the right, its
        characters one under the other in squares of the font size (letter
        spacing added between them), centred across the column; the columns
        as far apart as its lines would be set across (line spacing added). Punctuation and brackets take their
        vertical forms where the font has them; small kana move to the
        upper right of their square. (x, y) is the block's top left."""
        text = self._read(os.path.join(self.work, textfile))
        fontname, font = self.font_for(el), self._font_of(el, text)
        cols = text.split("\n")
        step = size + getattr(el, "letter_spacing", 0)
        pitch = self._column_pitch(el, size)
        x0, stem, out = round(x * self.sx), os.path.splitext(textfile)[0], []
        # the baseline of an ideographic square: 0.88 of the size below its top
        # (the em box of CJK fonts, whose typo ascender is 880 of 1000 units)
        base = round(size * 0.88)
        for k, col in enumerate(cols):
            left = x0 + (len(cols) - 1 - k) * pitch
            for j, ch in enumerate(col):
                if ch.isspace():
                    continue
                c = typeset.vertical_char(ch, lambda v: font.glyph(v) != 0)
                dx = (size - font.offsets(c, size)[1]) / 2
                dy = 0
                if ch in typeset.SMALL_KANA:
                    dx, dy = dx + size * 0.1, -size * 0.1
                cf = self._textfile(f"{stem}.v{k}.{j}.txt", c)
                out.append(f"drawtext=fontfile={fontname}:textfile={cf}:expansion=none:"
                           f"fontsize={size}:fontcolor={_hex(color)}:"
                           f"x={left + round(dx)}:y={y + j * step + base + round(dy)}-ascent"
                           + self._dressing(el, style))
        return ",".join(out) or "null"

    def _column_pitch(self, el, size):
        """How far apart the columns of vertical text are: as far as the
        lines of the same text set across."""
        return self._line_metrics(self.font_for(el), size, "H\nH",
                                  getattr(el, "line_spacing", 0))[1]

    def _lines(self, textfile, x, y, size, color, el):
        """Underline and strikethrough: a bar of the text's colour under each
        line (beside each column of vertical text, on its right) or through
        its middle."""
        under, strike = getattr(el, "underline", False), getattr(el, "strikethrough", False)
        if not (under or strike):
            return ""
        text = self._read(os.path.join(self.work, textfile))
        font = self._font_of(el, text)
        lines = text.split("\n")
        thick = max(1, round(size / 15))
        spacing, kerning = getattr(el, "letter_spacing", 0), getattr(el, "kerning", True)
        x0, bars = round(x * self.sx), []
        if getattr(el, "vertical", False):
            step = size + spacing
            pitch = self._column_pitch(el, size)
            for k, col in enumerate(lines):
                if not col.strip():
                    continue
                left = x0 + (len(lines) - 1 - k) * pitch
                h = len(col.rstrip()) * step - spacing
                if under:
                    bars.append((left + size + max(1, round(size * 0.08)), y, thick, h))
                if strike:
                    bars.append((left + (size - thick) // 2, y, thick, h))
        else:
            ascent, pitch = self._line_metrics(self.font_for(el), size, text,
                                               getattr(el, "line_spacing", 0))
            widths = [font.offsets(line.rstrip(), size, spacing, kerning)[1] for line in lines]
            block = max(widths)
            align = getattr(el, "align", "left") if len(lines) > 1 else "left"
            for k, w in enumerate(widths):
                if w <= 0:
                    continue
                left = x0 + round({"center": (block - w) / 2, "right": block - w}.get(align, 0))
                base = y + ascent + k * pitch
                if under:
                    bars.append((left, base + max(1, round(size * 0.08)), round(w), thick))
                if strike:
                    bars.append((left, base - round(size * 0.3) - thick // 2, round(w), thick))
        return "".join(f",drawbox=x={bx}:y={by}:w={max(1, bw)}:h={max(1, bh)}:"
                       f"color={_hex(color)}:t=fill" for bx, by, bw, bh in bars)

    def _plain(self, textfile, x, y, size, color, el=None, style=True):
        f = (f"drawtext=fontfile={self.font_for(el)}:textfile={textfile}:expansion=none:"
             f"fontsize={size}:fontcolor={_hex(color)}:x={round(x * self.sx)}:y={y}")
        f += self._dressing(el, style)
        if getattr(el, "line_spacing", 0):
            f += f":line_spacing={el.line_spacing}"
        # (lines to line up: the text's own, or those its box breaks it into)
        if (getattr(el, "align", "left") != "left"
                and ("\n" in getattr(el, "text", "") or getattr(el, "width", None))):
            if tools.drawtext_option("text_align", self.ffmpeg):
                f += f":text_align={'C' if el.align == 'center' else 'R'}"
            elif not self._align_warned:
                self._align_warned = True
                if self.reporter:
                    self.reporter.warn("this ffmpeg's drawtext cannot align lines (text_align "
                                       "came in ffmpeg 6.1): paragraphs are drawn left-aligned")
        return f

    def _spaced(self, textfile, x, y, size, color, el, style):
        """The text drawn a character at a time: letter spacing, and kerning
        switched off, which drawtext cannot do. Each character goes where
        the font's advances (and, with kerning, its kerning pairs) put it,
        on the baseline drawtext would give the whole text, so a text
        looks the same with no spacing either way. (Characters drawn alone
        are not shaped together: scripts that join letters want neither.)"""
        text = self._read(os.path.join(self.work, textfile))
        fontname, font = self.font_for(el), self._font_of(el, text)
        lines = text.split("\n")
        ascent, pitch = self._line_metrics(fontname, size, text, getattr(el, "line_spacing", 0))
        layouts = [font.offsets(line, size, getattr(el, "letter_spacing", 0),
                                getattr(el, "kerning", True)) for line in lines]
        block = max(w for _, w in layouts)
        align = getattr(el, "align", "left") if len(lines) > 1 else "left"
        x0, stem, out = round(x * self.sx), os.path.splitext(textfile)[0], []
        for k, (line, (offs, width)) in enumerate(zip(lines, layouts)):
            shift = {"center": (block - width) / 2, "right": block - width}.get(align, 0)
            base = y + ascent + k * pitch
            for j, (ch, off) in enumerate(zip(line, offs)):
                if ch.isspace():
                    continue
                cf = self._textfile(f"{stem}.{k}.{j}.txt", ch)
                out.append(f"drawtext=fontfile={fontname}:textfile={cf}:expansion=none:"
                           f"fontsize={size}:fontcolor={_hex(color)}:"
                           f"x={x0 + round(shift + off)}:y={base}-ascent"
                           + self._dressing(el, style))
        return ",".join(out) or "null"

    def _line_metrics(self, fontname, size, text, line_spacing):
        """(ascent, line pitch) of a text as drawtext lays it out: where its
        first baseline is below the y it is drawn at (the first line's top
        is at y), and how far apart its baselines are (the same for every
        line). Read off renders: the first line at y=0 and at y=K-ascent
        sits K-ascent apart, and two lines of one character a pitch apart."""
        key = (fontname, size, text, line_spacing)
        if key in self._metrics:
            return self._metrics[key]
        H = self.disc.height
        k = H // 2
        first = text.split("\n")[0]
        probe = self._textfile("metrics.txt", first if first.strip() else "H")
        a = self._render_gray(f"drawtext=fontfile={fontname}:textfile={probe}:expansion=none:"
                              f"fontsize={size}:fontcolor=white:x=0:y=0")
        b = self._render_gray(f"drawtext=fontfile={fontname}:textfile={probe}:expansion=none:"
                              f"fontsize={size}:fontcolor=white:x=0:y={k}-ascent")
        ta, tb = _top_row(a, self.dw), _top_row(b, self.dw)
        ascent = k + ta - tb if ta is not None and tb is not None else size
        pitch = size + line_spacing
        if "\n" in text:
            two = self._textfile("metrics2.txt", "H\nH")
            c = self._render_gray(f"drawtext=fontfile={fontname}:textfile={two}:expansion=none:"
                                  f"fontsize={size}:fontcolor=white:x=0:y=0"
                                  f":line_spacing={line_spacing}")
            rows = _ink_rows(c, self.dw)
            starts = [r for i, r in enumerate(rows) if i == 0 or r != rows[i - 1] + 1]
            if len(starts) >= 2:
                pitch = starts[1] - starts[0]
        self._metrics[key] = (ascent, pitch)
        return ascent, pitch

    def _render_gray(self, vf):
        """One display-sized frame of white-on-black drawing, in gray bytes."""
        tools.check_cancelled()
        H = self.disc.height
        cmd = [self.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
               f"color=c=black:s={self.dw}x{H}:r=1:d=1", "-vf", vf + ",format=gray",
               "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
        p = subprocess.run(cmd, cwd=self.work, capture_output=True, timeout=300)
        if p.returncode != 0 or len(p.stdout) < self.dw * H:
            raise ToolFailedError("ffmpeg could not render menu text",
                                  details={"output": tools.tail(p.stderr.decode("utf-8", "replace"))})
        return p.stdout[:self.dw * H]

    def _squeeze(self):
        return f"scale={self.disc.width}:{self.disc.height}:flags=lanczos,setsar=1"

    # -- measuring ---------------------------------------------------------------
    def measure(self, menu_id, button):
        """Render one label alone; return its glyph Mask (storage pixels)."""
        mask = self.glyphs(f"{menu_id}.{button.id}.label", button.label, button)
        if mask.bbox() is None:
            raise ProjectError(f"menu {menu_id!r}: label of button {button.id!r} is empty "
                               "or entirely off-screen", code="label_off_menu",
                               params={"menu": menu_id, "button": button.id})
        return mask

    def glyphs(self, name, text, el):
        """The glyph Mask (storage pixels) of `text` drawn as `el` places it,
        without its outline or shadow."""
        key = self._glyphs_key(name, text, el)
        if key in self._glyphs:
            return self._glyphs[key]
        tools.check_cancelled()     # (the app's menu check, stopped by a newer one; §374)
        W, H = self.disc.width, self.disc.height
        vf = self._glyphs_filter(name, text, el)
        cmd = [self.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
               f"color=c=black:s={self.dw}x{H}:r=1:d=1", "-vf", vf, "-frames:v", "1",
               "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
        p = subprocess.run(cmd, cwd=self.work, capture_output=True, timeout=300)
        if p.returncode != 0 or len(p.stdout) < W * H:
            raise ToolFailedError("ffmpeg could not render menu text",
                                  details={"output": tools.tail(p.stderr.decode("utf-8", "replace"))})
        mask = self._glyphs[key] = png4.Mask.from_gray(p.stdout[:W * H], W, H, threshold=110)
        return mask

    @staticmethod
    def _glyphs_key(name, text, el):
        return (name, text, el.x, el.y, el.size, getattr(el, "font", None),
                getattr(el, "align", None), getattr(el, "line_spacing", 0),
                getattr(el, "bold", False), getattr(el, "italic", False),
                getattr(el, "letter_spacing", 0), getattr(el, "kerning", True),
                getattr(el, "width", None), getattr(el, "height", None),
                getattr(el, "vertical", False), getattr(el, "underline", False),
                getattr(el, "strikethrough", False))

    def _glyphs_filter(self, name, text, el):
        tf = self._textfile(f"{name}.txt", text)
        return (self._drawtext(tf, el.x, el.y, el.size, "#FFFFFF", el,
                               style=False) + "," + self._squeeze() + ",format=gray")

    def _measure_together(self, menu):
        """The glyph masks of a menu's labels (§475)."""
        self.glyphs_together([(f"{menu.id}.{b.id}.label", b.label, b) for b in menu.buttons
                              if b.label and not b.image and b.highlight != "drawn"])

    def glyphs_together(self, items):
        """The glyph masks of several texts, each (name, text, element), drawn
        by one ffmpeg, a picture each, instead of one after another: starting
        ffmpeg takes longer than drawing a label (§475). What does not come
        out here is left to glyphs(), which says what is wrong with it."""
        todo = {}
        for name, text, el in items:
            key = self._glyphs_key(name, text, el)
            if key in self._glyphs or key in todo:
                continue
            try:
                todo[key] = self._glyphs_filter(name, text, el)
            except OncemoreError:
                pass
        # (the pictures come back as they are: 24 MB of them at a time, §481)
        some, keys = max(2, (24 << 20) // (self.disc.width * self.disc.height)), list(todo)
        for k in range(0, len(keys), some):
            self._draw_together({key: todo[key] for key in keys[k:k + some]})

    def _draw_together(self, todo):
        if len(todo) < 2:
            return
        tools.check_cancelled()
        W, H, n = self.disc.width, self.disc.height, len(todo)
        graph = (f"[0:v]split={n}" + "".join(f"[c{i}]" for i in range(n)) + ";"
                 + "".join(f"[c{i}]{vf}[v{i}];" for i, vf in enumerate(todo.values()))
                 + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}")
        cmd = [self.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
               f"color=c=black:s={self.dw}x{H}:r=1:d=1", "-filter_complex", graph,
               "-fps_mode", "passthrough", "-frames:v", str(n), "-f", "rawvideo",
               "-pix_fmt", "gray", "pipe:1"]
        try:
            p = subprocess.run(cmd, cwd=self.work, capture_output=True, timeout=300)
        except (OSError, subprocess.SubprocessError):
            return
        if p.returncode != 0 or len(p.stdout) != n * W * H:
            return
        for i, key in enumerate(todo):
            self._glyphs[key] = png4.Mask.from_gray(p.stdout[i * W * H:(i + 1) * W * H],
                                                    W, H, threshold=110)

    def image_box(self, menu_id, button, path=None):
        """(display width, height, storage width) of an image button's picture
        (or of `path`, e.g. its highlight picture, placed the same way)."""
        path = path or button.image
        info = self._probe(path)
        nw, nh = info.get("width"), info.get("height")
        if not (nw and nh):
            raise ProjectError(f"menu {menu_id!r}: button {button.id!r}: cannot read "
                               f"{os.path.basename(path)} as a picture")
        sw = button.width or max(8, round(nw / self.sx))
        dwid = max(2, round(sw * self.sx))
        h = max(2, round(dwid * nh / nw))
        if button.x + sw > self.disc.width or button.y + h > self.disc.height:
            raise ProjectError(f"menu {menu_id!r}: image of button {button.id!r} "
                               f"({sw}x{h} at {button.x},{button.y}) runs off the "
                               f"{self.disc.width}x{self.disc.height} menu; make it smaller "
                               "or move it", code="image_off_menu",
                               params={"menu": menu_id, "button": button.id})
        return dwid, h, sw

    def image_mask(self, menu_id, button, path=None):
        """Opaque pixels of an image button (or of `path` placed like it), in
        storage pixels."""
        path = path or button.image
        dwid, h, _ = self.image_box(menu_id, button, path)
        W, H = self.disc.width, self.disc.height
        graph = (f"[1:v]scale={dwid}:{h},format=rgba,alphaextract[a];"
                 f"[0:v][a]overlay={round(button.x * self.sx)}:{button.y},"
                 + self._squeeze() + ",format=gray")
        cmd = [self.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
               f"color=c=black:s={self.dw}x{H}:r=1:d=1", "-i", path,
               "-filter_complex", graph, "-frames:v", "1",
               "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
        p = subprocess.run(cmd, cwd=self.work, capture_output=True, timeout=300)
        if p.returncode != 0 or len(p.stdout) < W * H:
            raise ToolFailedError("ffmpeg could not read a button image",
                                  details={"output": tools.tail(p.stderr.decode("utf-8", "replace"))})
        mask = png4.Mask.from_gray(p.stdout[:W * H], W, H, threshold=128)
        if mask.bbox() is None:
            raise ProjectError(f"menu {menu_id!r}: image of button {button.id!r} is fully "
                               "transparent; use highlight \"frame\"", code="image_transparent",
                               params={"menu": menu_id, "button": button.id})
        return mask

    # -- turned / mirrored objects ------------------------------------------------
    # An object with a rotation or a flip is drawn on a layer of its own:
    # the layer is cut to a square around the object's centre (large enough
    # for any turn), mirrored, turned about that centre and laid back. The
    # turn is in display pixels, as the person sees the menu.
    @staticmethod
    def turned(el):
        return bool(getattr(el, "rotate", 0)) or bool(getattr(el, "flip", None))

    @staticmethod
    def _turn(el, fill):
        f = []
        if el.flip in ("horizontal", "both"):
            f.append("hflip")
        if el.flip in ("vertical", "both"):
            f.append("vflip")
        if el.rotate:
            f.append(f"rotate=a={math.radians(el.rotate):.6f}:c={fill}")
        return ",".join(f)

    def pivot(self, menu_id, el, kind, i=None):
        """(centre x, centre y, radius) of an object, in whole display
        pixels: what it turns about, and half the side of its square."""
        margin = 4
        if kind in ("shape", "image"):
            w, h = el.w * self.sx, el.h
            cx, cy = el.x * self.sx + w / 2, el.y + h / 2
        elif kind == "button" and (el.image or (el.highlight_image and not el.label)):
            dwid, h, _ = self.image_box(menu_id, el, el.image or el.highlight_image)
            w, cx, cy = dwid, el.x * self.sx + dwid / 2, el.y + h / 2
            margin += 4                     # (its highlight frame)
        else:
            name = f"{menu_id}.{el.id}.label" if kind == "button" else f"{menu_id}.text{i}"
            text = el.label if kind == "button" else el.text
            box = self.glyphs(name, text, el).bbox()
            if box is None:
                raise ProjectError(f"menu {menu_id!r}: a turned text is empty or off-screen")
            x0, y0, x1, y1 = box
            w, h = (x1 - x0 + 1) * self.sx, y1 - y0 + 1
            cx, cy = (x0 + x1 + 1) / 2 * self.sx, (y0 + y1 + 1) / 2
            margin += (el.outline_width if el.outline else 0) + \
                (el.shadow_offset if el.shadow else 0) + 8      # (+ a button's underline)
        return round(cx), round(cy), math.ceil(math.hypot(w, h) / 2) + margin

    def turned_layer(self, source, el, pivot):
        """Filter chain turning `source` (an RGBA picture of the whole menu
        with the object where it stands) about the object's centre. Returns
        (chain, x, y): the turned square and where it goes."""
        cx, cy, r = pivot
        chain = (f"{source},pad={self.dw + 2 * r}:{self.disc.height + 2 * r}:{r}:{r}:"
                 f"color=0x00000000,crop={2 * r}:{2 * r}:{cx}:{cy},{self._turn(el, '0x00000000')}")
        return chain, cx - r, cy - r

    def turned_mask(self, name, el, shapes, pivot, stroke=3):
        """Highlight shapes (storage pixels) turned like their button."""
        W, H = self.disc.width, self.disc.height
        c = png4.Canvas(W, H)
        for sh in shapes:
            if isinstance(sh, png4.Mask):
                c.blit_mask(sh, 1)
            elif sh[0] == "fill":
                c.fill_rect(*sh[1], 1)
            elif sh[0] == "frame":
                c.stroke_rect(*sh[1], 1, width=stroke)
        src = os.path.join(self.work, f"{name}.turn.png")
        png4.write_indexed_png(src, c, [(0, 0, 0, 255), (255, 255, 255, 255)])
        cx, cy, r = pivot
        graph = (f"[1:v]scale={self.dw}:{H}:flags=neighbor,format=gray,"
                 f"pad={self.dw + 2 * r}:{H + 2 * r}:{r}:{r}:color=black,"
                 f"crop={2 * r}:{2 * r}:{cx}:{cy},{self._turn(el, 'black')}[t];"
                 f"[0:v][t]overlay={cx - r}:{cy - r}," + self._squeeze() + ",format=gray")
        cmd = [self.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
               f"color=c=black:s={self.dw}x{H}:r=1:d=1", "-i", src,
               "-filter_complex", graph, "-frames:v", "1",
               "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
        p = subprocess.run(cmd, cwd=self.work, capture_output=True, timeout=300)
        if p.returncode != 0 or len(p.stdout) < W * H:
            raise ToolFailedError("ffmpeg could not turn a button's highlight",
                                  details={"output": tools.tail(p.stderr.decode("utf-8", "replace"))})
        return png4.Mask.from_gray(p.stdout[:W * H], W, H, threshold=110)

    # -- geometry ----------------------------------------------------------------
    def layout(self, menu, overlaps=None):
        """Button areas, highlight shapes and routing. Overlapping buttons are
        an error, unless `overlaps` (a list) is given to collect them (the
        app outlines them).

        A width that is the theme's, not the menu's own (a chapter menu, a
        names menu, any menu that sets none), is taken only as far as the
        buttons stay apart: a frame round a label grows with it, and a theme
        must not make a menu nobody laid out by hand unbuildable (§191)."""
        hw = getattr(menu, "highlight_width", 3)
        if getattr(menu, "themed_width", False):
            for width in range(hw, 3, -1):
                found = []
                geoms = self._layout(menu, found, width)
                if not found:
                    return geoms
            hw = min(hw, 3)
        return self._layout(menu, overlaps, hw)

    def _layout(self, menu, overlaps, hw):
        W, H = self.disc.width, self.disc.height
        # frames and underlines this thick (3 unless the menu says otherwise;
        # DECISIONS §181): a frame round letters a pixel clear of them, so a
        # thicker one reaches further out; a frame round a picture at most 4
        # out, as before, so a thicker one goes over the picture's edge and
        # the button's area stays where it was (none comes to overlap another).
        # The numbers are the DVD menu's: on a Blu-ray's larger frame they grow
        # as its letters do, and so does the room between letters and line
        # (§532; the room round a button's area does not, so none grows into
        # the next)
        kx, ky = getattr(self.disc, "nav_scale", (1, 1))
        hw, out, pic, gap = (max(1, round(n * ky)) for n in (hw, hw + 1, min(4, hw + 1), 3))
        self._measure_together(menu)
        # (a chapter menu's label frames as high as the page's tallest label,
        # at the same place under each picture: from the letters' tops and
        # bottoms of every label, measured from each button's y; §229)
        even = None
        if getattr(menu, "even_frames", False):
            reach = [(lambda bb: (bb[1] - b.y, bb[3] - b.y))(self.measure(menu.id, b).bbox())
                     for b in menu.buttons if b.thumb and b.label and not b.image
                     and not b.highlight_image and b.highlight == "frame"
                     and not self.turned(b)]
            if reach:
                even = (min(r[0] for r in reach), max(r[1] for r in reach))
        geoms = []
        for b in menu.buttons:
            if b.highlight == "drawn":
                a = b.area
                shape = self.area_shape(a, hw)
                x0, y0 = max(0, a.x - 2), max(0, a.y - 2)
                x1, y1 = min(W - 1, a.x + a.w + 1), min(H - 2, a.y + a.h + 1)
                y0 -= y0 % 2
                y1 += y1 % 2
                geoms.append(ButtonGeom(b.id, (x0, y0, x1, y1), [shape], b.action,
                                        auto=b.auto_activate))
                continue
            if b.highlight_image:
                hl = self.image_mask(menu.id, b, b.highlight_image)
                hb = hl.bbox()
                if hb is None:
                    raise ProjectError(f"menu {menu.id!r}: highlight picture of button "
                                       f"{b.id!r} is fully transparent")
                if b.image:
                    _, h, sw = self.image_box(menu.id, b)
                    body = (b.x, b.y, b.x + sw - 1, b.y + h - 1)
                elif b.label:
                    body = self.measure(menu.id, b).bbox()
                else:
                    body = hb        # an area of the background (e.g. from Photoshop)
                if b.thumb:
                    t = b.thumb
                    body = (min(body[0], t.x), min(body[1], t.y),
                            max(body[2], t.x + t.w), max(body[3], t.y + t.h))
                x0, y0 = max(0, min(body[0], hb[0]) - 2), max(0, min(body[1], hb[1]) - 2)
                x1, y1 = min(W - 1, max(body[2], hb[2]) + 2), min(H - 2, max(body[3], hb[3]) + 2)
                y0 -= y0 % 2
                y1 += y1 % 2
                geoms.append(ButtonGeom(b.id, (x0, y0, x1, y1), [hl], b.action,
                                        auto=b.auto_activate))
                continue
            if b.image:
                _, h, sw = self.image_box(menu.id, b)
                if b.highlight == "shape":
                    mask = self.image_mask(menu.id, b)
                    shapes = [mask]
                    x0, y0, x1, y1 = mask.bbox()
                else:
                    frame = (b.x - pic, b.y - pic, b.x + sw + pic - 1, b.y + h + pic - 1)
                    shapes = [("frame", frame)]
                    x0, y0, x1, y1 = frame
                x0, y0 = max(0, x0 - 2), max(0, y0 - 2)
                x1, y1 = min(W - 1, x1 + 2), min(H - 2, y1 + 2)
                y0 -= y0 % 2
                y1 += y1 % 2
                geoms.append(ButtonGeom(b.id, (x0, y0, x1, y1), shapes, b.action,
                                        auto=b.auto_activate))
                continue
            if b.thumb and not b.label:
                # (a picture with no label, a chapter menu's without labels:
                # the frame round the picture shows it, whatever its
                # highlight says, as it has no letters to light up; §389)
                t = b.thumb
                frame = (t.x - pic, t.y - pic, t.x + t.w + pic, t.y + t.h + pic)
                x0, y0 = max(0, frame[0] - 4), max(0, frame[1] - 4)
                x1, y1 = min(W - 1, frame[2] + 4), min(H - 2, frame[3] + 4)
                y0 -= y0 % 2
                y1 += y1 % 2
                geoms.append(ButtonGeom(b.id, (x0, y0, x1, y1), [("frame", frame)], b.action,
                                        auto=b.auto_activate))
                continue
            mask = self.measure(menu.id, b)
            x0, y0, x1, y1 = mask.bbox()
            # the letters ("shape"), with a line under them ("underline"), or
            # a frame around them ("frame")
            shapes = [mask] if b.highlight != "frame" else []
            if b.highlight == "frame":
                if even and b.thumb and not self.turned(b):
                    y0, y1 = b.y + even[0], b.y + even[1]
                x0, y0, x1, y1 = x0 - out, y0 - out, x1 + out, y1 + out
                shapes.append(("frame", (x0, y0, x1, y1)))
            if b.thumb:
                t = b.thumb
                frame = (t.x - pic, t.y - pic, t.x + t.w + pic, t.y + t.h + pic)
                if b.highlight != "shape":
                    shapes.append(("frame", frame))
                x0, y0 = min(x0, frame[0]), min(y0, frame[1])
                x1, y1 = max(x1, frame[2]), max(y1, frame[3])
            elif b.highlight == "underline" and not getattr(b, "underline", False):
                # (one with a line of its own lights that one, no second line; §484)
                ul = (x0, y1 + gap, x1, y1 + gap + hw)
                shapes.append(("fill", ul))
                y1 = ul[3]
            x0, y0 = max(0, x0 - 6), max(0, y0 - 4)
            x1, y1 = min(W - 1, x1 + 6), min(H - 2, y1 + 4)
            y0 -= y0 % 2
            y1 += y1 % 2
            geoms.append(ButtonGeom(b.id, (x0, y0, x1, y1), shapes, b.action,
                                    auto=b.auto_activate))
        for g in geoms:
            g.stroke = hw
        for g, b in zip(geoms, menu.buttons):
            # (a drawn one stays as drawn; a picture with no label keeps its
            # frame where the picture is, which does not turn)
            if self.turned(b) and b.highlight != "drawn" and (b.label or not b.thumb):
                self._turn_geom(menu, g, b, pic)
        for i, a in enumerate(geoms):
            for b in geoms[i + 1:]:
                if a.rect[0] < b.rect[2] and b.rect[0] < a.rect[2] and \
                        a.rect[1] < b.rect[3] and b.rect[1] < a.rect[3]:
                    if overlaps is not None:
                        overlaps.append([a.id, b.id])
                        continue
                    raise ProjectError(
                        f"menu {menu.id!r}: buttons {a.id!r} and {b.id!r} overlap "
                        f"({a.rect} vs {b.rect}); move them apart", code="buttons_overlap",
                        params={"menu": menu.id, "a": a.id, "b": b.id})
        nav = navigation.compute([(g.id, (g.rect[0] / kx, g.rect[1] / ky, g.rect[2] / kx,
                                          g.rect[3] / ky), b.nav)
                                  for g, b in zip(geoms, menu.buttons)])
        for g in geoms:
            g.nav = nav[g.id]
        return geoms

    @staticmethod
    def area_shape(a, stroke=3):
        """The shape of a drawn highlight (storage pixels): a rectangle, or an
        ellipse as a mask; filled, or its outline `stroke` pixels thick."""
        if a.form == "rectangle":
            return ("fill" if a.filled else "frame", (a.x, a.y, a.x + a.w, a.y + a.h))
        cx, cy = a.x + a.w / 2, a.y + a.h / 2

        def span(rx, ry, y):
            d = (y + 0.5 - cy) / ry if ry > 0 else 2
            if abs(d) > 1:
                return None
            half = rx * math.sqrt(1 - d * d)
            x0, x1 = round(cx - half), round(cx + half)
            return (x0, x1) if x1 > x0 else None

        runs = []
        for y in range(a.y, a.y + a.h):
            outer = span(a.w / 2, a.h / 2, y)
            if outer is None:
                continue
            inner = None if a.filled else span(a.w / 2 - stroke, a.h / 2 - stroke, y)
            if inner is None:
                runs.append((y, *outer))
            else:
                runs += [(y, outer[0], inner[0]), (y, inner[1], outer[1])]
        return png4.Mask(a.x + a.w, a.y + a.h, [r for r in runs if r[2] > r[1]])

    def _turn_geom(self, menu, g, b, pic):
        """A turned button: its highlight turned with it (not its thumbnail's
        frame, `pic` pixels round the thumbnail, which stays where that is)."""
        W, H = self.disc.width, self.disc.height
        frame = None
        if b.thumb:
            t = b.thumb
            frame = ("frame", (t.x - pic, t.y - pic, t.x + t.w + pic, t.y + t.h + pic))
        body = [sh for sh in g.shape if not (frame and not isinstance(sh, png4.Mask)
                                              and tuple(sh) == frame)]
        mask = self.turned_mask(f"{menu.id}.{b.id}", b, body,
                                self.pivot(menu.id, b, "button"), g.stroke)
        box = mask.bbox()
        if box is None:
            raise ProjectError(f"menu {menu.id!r}: button {b.id!r} is turned entirely "
                               "off the menu")
        x0, y0, x1, y1 = box
        shapes = [mask]
        if frame and frame in [tuple(sh) for sh in g.shape if not isinstance(sh, png4.Mask)]:
            shapes.append(frame)
            f = frame[1]
            x0, y0, x1, y1 = min(x0, f[0]), min(y0, f[1]), max(x1, f[2]), max(y1, f[3])
        x0, y0 = max(0, x0 - 4), max(0, y0 - 4)
        x1, y1 = min(W - 1, x1 + 4), min(H - 2, y1 + 4)
        y0 -= y0 % 2
        y1 += y1 % 2
        g.rect, g.shape = (x0, y0, x1, y1), shapes

    def highlight_canvas(self, geoms, only=None, outline=False, index_of=None):
        """The buttons' shapes on a canvas, in palette index 1 (or
        index_of(geom); 0 leaves a button out)."""
        c = png4.Canvas(self.disc.width, self.disc.height)
        for g in geoms:
            if only is not None and g.id != only:
                continue
            idx = index_of(g) if index_of else 1
            for s in g.shape if idx else ():
                if isinstance(s, png4.Mask):
                    c.blit_mask(s, idx)
                elif s[0] == "fill":
                    c.fill_rect(*s[1], idx)
                elif s[0] == "frame":
                    c.stroke_rect(*s[1], idx, width=g.stroke)
            if outline:
                c.stroke_rect(g.rect[0], g.rect[1], g.rect[2] + 1, g.rect[3] + 1, 2, width=1)
        return c

    def state_canvas(self, menu, geoms, state, button=None, every=False, outline=False):
        """What the subpicture shows: index 1 = the button(s) in `state`
        (highlight / select), 3 = the other buttons in the normal colour (when
        the menu has one), 2 = outlines. state "normal": every button in the
        normal colour; "none": no subpicture at all."""
        active = set()
        if state in ("highlight", "select"):
            active = {g.id for g in geoms} if every else {button}
        show_normal = bool(menu.normal_color) and state != "none"
        return self.highlight_canvas(geoms, outline=outline,
                                     index_of=lambda g: 1 if g.id in active else (3 if show_normal else 0))

    def state_palette(self, menu, color):
        return [(0, 0, 0, 0), png4.parse_color(color or "#00000000"), (0, 255, 255, 255),
                png4.parse_color(menu.normal_color or "#00000000")]

    # -- rendering ---------------------------------------------------------------
    def _probe(self, path):
        if path not in self._probe_cache:
            self._probe_cache[path] = encode.probe(path)
        return self._probe_cache[path]

    def thumbnails(self, menu):
        out = []
        for b in menu.buttons:
            if not b.thumb:
                continue
            t = b.thumb
            title = self.project.title(t.title_id)
            if any(c.duration is None for c in title.clips):    # (no build resolved them)
                clips.resolve(title, self.project.disc_for(title), self._probe)
            # a title made of clips: the file and moment playing at that time
            slide, fit = slide_at(title, t.time), encode.title_fit(title)
            source, at = (slide.image, 0.0) if slide else source_at(title, t.time)
            if slide:
                fit.update(fill=(slide.fit or title.slideshow.fit) == "fill",
                           pad_color=encode.pad_color(title.slideshow.background_color))
            info = self._probe(source)
            size = (int(round(t.w * self.sx / 2)) * 2, t.h)
            path = os.path.join(self.work, f"{menu.id}.{b.id}.thumb.png")
            if not info.get("has_video") and info.get("has_audio"):
                # a title from a sound file: its still picture, or black
                if title.picture:
                    pic = self._probe(title.picture)
                    encode.extract_thumbnail(title.picture, pic, self.project.disc_for(title),
                                             0.0, size, path,
                                             os.path.join(self.logs, f"thumb-{menu.id}-{b.id}.log"),
                                             fit=fit)
                else:
                    png4.write_indexed_png(path, png4.Canvas(*size), [(0, 0, 0, 255)])
                out.append(self._masked(menu, b, path, size))
                continue
            if t.animated and menu.background_video:
                # a moving thumbnail: the chapter itself, fitted like the title
                w, h = size
                start = max(0.0, min(at, (info.get("duration") or at + 1) - 1.0))
                num, den = self.disc.fps
                dur = self.menu_duration(menu)
                # every input finite: the clip is read for the menu's length only
                # and held on its last frame if the chapter is shorter
                vf = (encode.fit_filter(info, self.project.disc_for(title), fps=False, **fit)
                      + f",scale=iw*sar:ih,setsar=1,scale={w}:{h}:force_original_aspect_ratio="
                        f"decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={num}/{den},"
                        f"tpad=stop_mode=clone:stop_duration={dur:.3f}")
                if t.mask in ("rounded", "ellipse"):
                    vf += "," + mask_filter(t.mask, w, h)
                out.append((source, round(t.x * self.sx), t.y, vf,
                            ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}"]))
                continue
            encode.extract_thumbnail(source, info, self.project.disc_for(title), at,
                                     size, path,
                                     os.path.join(self.logs, f"thumb-{menu.id}-{b.id}.log"),
                                     fit=fit)
            out.append(self._masked(menu, b, path, size))
        return out

    def _masked(self, menu, b, path, size):
        """A still thumbnail's overlay entry, cut to its mask: a shape
        (filtered as it is placed), or a picture whose opaque pixels show it
        (made into a PNG with that alpha)."""
        t = b.thumb
        x, y = round(t.x * self.sx), t.y
        if t.mask_image:
            out = os.path.join(self.work, f"{menu.id}.{b.id}.thumb-masked.png")
            w, h = size
            tools.run([self.ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", path, "-i", t.mask_image,
                       "-filter_complex", f"[1:v]scale={w}:{h},format=rgba,alphaextract[m];"
                                          f"[0:v]scale={w}:{h},format=rgba[t];[t][m]alphamerge[o]",
                       "-map", "[o]", "-frames:v", "1", "-update", "1", out],
                      log=os.path.join(self.logs, f"thumb-{menu.id}-{b.id}-mask.log"),
                      what="ffmpeg (thumbnail mask)")
            return (out, x, y)
        if t.mask in ("rounded", "ellipse"):
            return (path, x, y, mask_filter(t.mask, *size))
        return (path, x, y)

    def compose(self, menu, transparent=False, animate=False):
        """ffmpeg inputs + filter_complex drawing the menu, ending in [out].

        Input 0 is the background: a still image, a colour, or (motion menu)
        a video converted to the disc frame rate. Thumbnails are single
        images; overlay keeps showing their last frame, so the same graph
        works for one frame or a whole video. transparent: no background at
        all, the rest drawn on a transparent RGBA picture (a pop-up menu).
        """
        H = self.disc.height
        inputs = []
        num, den = self.disc.fps
        # objects coming in (animate): the menu over its whole length; without
        # `animate` every object is drawn where it comes to rest
        moving = animate and animated(menu)
        dur = self.menu_duration(menu) if moving else None
        loop = ["-loop", "1", "-framerate", f"{num}/{den}", "-t", f"{dur:.3f}"] if moving else []
        if transparent:
            # (rgba chosen in the source itself, or its alpha is lost)
            inputs += ["-f", "lavfi", "-i", f"color=c=black@0.0:s={self.dw}x{H}:d=1,format=rgba"]
            bg = "[0:v]format=rgba"
        elif menu.background_video:
            num, den = self.disc.fps
            inputs += ["-i", menu.background_video]
            # tpad: hold the last frame if `duration` is longer than the video
            bg = (f"[0:v]fps={num}/{den},"
                  f"tpad=stop_mode=clone:stop_duration={self.menu_duration(menu):.3f},"
                  f"{adjust_filter(menu.background_adjust, ',')}"
                  f"scale={self.dw}:{H}:force_original_aspect_ratio=decrease,"
                  f"pad={self.dw}:{H}:(ow-iw)/2:(oh-ih)/2:color={_hex(menu.background_color)},"
                  f"setsar=1,format=rgb24")
        elif menu.background:
            inputs += loop + ["-i", menu.background]
            bg = (f"[0:v]{adjust_filter(menu.background_adjust, ',')}"
                  f"scale={self.dw}:{H}:force_original_aspect_ratio=decrease,"
                  f"pad={self.dw}:{H}:(ow-iw)/2:(oh-ih)/2:color={_hex(menu.background_color)},"
                  f"setsar=1,format=rgb24")
        else:
            length = f"r={num}/{den}:d={dur:.3f}" if moving else "d=1"
            inputs += ["-f", "lavfi", "-i",
                       f"color=c={_hex(menu.background_color)}:s={self.dw}x{H}:{length}"]
            bg = "[0:v]format=rgb24"
        chains = [bg + "[bg0]"]
        cur = "bg0"
        if any(self.turned(s) for s in menu.shapes) or (menu.shapes and transparent):
            # (drawbox leaves the alpha alone, and cannot turn: shapes are
            # overlaid instead)
            for k, s in enumerate(menu.shapes):
                w, h = max(1, round(s.w * self.sx)), s.h
                x, y, turn = round(s.x * self.sx), s.y, ""
                if self.turned(s):
                    cx, cy, r = self.pivot(menu.id, s, "shape")
                    turn = (f",pad={2 * r}:{2 * r}:(ow-iw)/2:(oh-ih)/2:color=0x00000000,"
                            + self._turn(s, "0x00000000"))
                    x, y = cx - r, cy - r
                chains.append(f"color=c={_hex(s.color)}:s={w}x{h}:d=1,format=rgba{turn}[shape{k}]")
                chains.append(f"[{cur}][shape{k}]overlay={x}:{y}[shp{k}]")
                cur = f"shp{k}"
        elif menu.shapes:
            boxes = ",".join(
                f"drawbox=x={round(s.x * self.sx)}:y={s.y}:w={max(1, round(s.w * self.sx))}:"
                f"h={s.h}:color={_hex(s.color)}:t=fill" for s in menu.shapes)
            chains.append(f"[{cur}]{boxes}[shp]")
            cur = "shp"

        def placed(path, el, kind, x, y, pre):
            if not self.turned(el):
                return (path, x, y, pre)
            cx, cy, r = self.pivot(menu.id, el, kind)
            return (path, cx - r, cy - r, f"{pre},pad={2 * r}:{2 * r}:(ow-iw)/2:(oh-ih)/2:"
                                          f"color=0x00000000,{self._turn(el, '0x00000000')}")
        overlays = []
        for p in menu.images:
            fade = f",colorchannelmixer=aa={p.opacity:.3f}" if p.opacity < 1 else ""
            w, h = max(1, round(p.w * self.sx)), p.h
            a = p.animate if moving else None
            grow = f",{_growing(a)}" if a and a.scale != 1 else ""
            entry = placed(p.file, p, "image", round(p.x * self.sx), p.y,
                           f"{adjust_filter(p.adjust, ',')}scale={w}:{h},format=rgba{grow}{fade}")
            if a and a.keys:
                # key frames: moved and faded by them (§247)
                path, x, y, pre = entry
                pre += self.key_fade(f"colorchannelmixer@{menu.id}_im{len(overlays)}", a.keys)
                entry = (path, f"'{x}+{_keyed(a.keys, 1, self.sx)}'",
                         f"'{y}+{_keyed(a.keys, 2)}'", pre, loop)
            elif a:
                path, x, y, pre = entry
                if a.fade:
                    pre += f",fade=t=in:st={a.start:.3f}:d={a.duration:.3f}:alpha=1"
                x = f"'{x}+{round(a.dx * self.sx)}*(1-{_progress(a)})'"
                y = f"'{y}+{a.dy}*(1-{_progress(a)})'"
                entry = (path, x, y, pre, loop)
            overlays.append(entry)
        overlays += list(self.thumbnails(menu))
        for b in menu.buttons:
            if b.image:
                dwid, h, _ = self.image_box(menu.id, b)
                overlays.append(placed(b.image, b, "button", round(b.x * self.sx), b.y,
                                       f"scale={dwid}:{h},format=rgba"))
        for i, (path, x, y, *rest) in enumerate(overlays, 1):
            pre = rest[0] if rest else None
            opts = rest[1] if len(rest) > 1 else []
            inputs += list(opts) + ["-i", path]
            src = f"[{i}:v]"
            if pre:
                chains.append(f"{src}{pre}[im{i}]")
                src = f"[im{i}]"
            chains.append(f"[{cur}]{src}overlay={x}:{y}[bg{i}]")
            cur = f"bg{i}"
        draws, turned, coming = [], [], []
        for i, t in enumerate(menu.texts):
            tf = self._textfile(f"{menu.id}.text{i}.txt", t.text)
            text = self._drawtext(tf, t.x, t.y, t.size, t.color, t)
            if moving and t.animate:
                coming.append((text, t, self.pivot(menu.id, t, "text", i) if self.turned(t) else None))
            elif self.turned(t):
                turned.append((text, t, self.pivot(menu.id, t, "text", i)))
            else:
                draws.append(text)
        for b in menu.buttons:
            if b.image or not b.label:
                continue
            tf = self._textfile(f"{menu.id}.{b.id}.label.txt", b.label)
            text = self._drawtext(tf, b.x, b.y, b.size, b.color, b)
            if self.turned(b):
                turned.append((text, b, self.pivot(menu.id, b, "button")))
            else:
                draws.append(text)
        if draws:
            chains.append(f"[{cur}]" + ",".join(draws) + "[txt]")
            cur = "txt"
        for k, (text, el, pivot) in enumerate(turned):
            # (drawn alone on a clear layer of the menu's size, then turned)
            chain, x, y = self.turned_layer(
                f"color=c=0x00000000:s={self.dw}x{H}:d=1,format=rgba,{text}", el, pivot)
            chains.append(f"{chain}[turn{k}]")
            chains.append(f"[{cur}][turn{k}]overlay={x}:{y}[tl{k}]")
            cur = f"tl{k}"
        for k, (text, el, pivot) in enumerate(coming):
            # (a text coming in: drawn alone on a clear layer that moves and fades)
            a = el.animate
            layer = f"color=c=0x00000000:s={self.dw}x{H}:r={num}/{den}:d={dur:.3f},format=rgba,{text}"
            chain, x, y = self.turned_layer(layer, el, pivot) if pivot else (layer, 0, 0)
            if a.keys:
                chain += self.key_fade(f"colorchannelmixer@{menu.id}_tx{k}", a.keys)
                chains.append(f"{chain}[come{k}]")
                chains.append(f"[{cur}][come{k}]overlay=x='{x}+{_keyed(a.keys, 1, self.sx)}':"
                              f"y='{y}+{_keyed(a.keys, 2)}'[cm{k}]")
                cur = f"cm{k}"
                continue
            if a.fade:
                chain += f",fade=t=in:st={a.start:.3f}:d={a.duration:.3f}:alpha=1"
            chains.append(f"{chain}[come{k}]")
            chains.append(f"[{cur}][come{k}]overlay=x='{x}+{round(a.dx * self.sx)}*(1-{_progress(a)})':"
                          f"y='{y}+{a.dy}*(1-{_progress(a)})'[cm{k}]")
            cur = f"cm{k}"
        chains.append(f"[{cur}]{self._squeeze()}[out]")
        return inputs, ";".join(chains)

    def key_fade(self, name, keys):
        """Filters giving an RGBA stream the opacity of its key frames (§247):
        colorchannelmixer's alpha gain, set for every frame of each change
        by sendcmd (ffmpeg has no expression of time for it); "" when the
        key frames never make it less than opaque."""
        if all(k[3] == 1 for k in keys):
            return ""
        kind, _, own = name.partition("@")
        name = f"{kind}@{re.sub(r'[^A-Za-z0-9_]', '_', own)}"
        num, den = self.disc.fps
        lines, t = [], keys[0][0]
        for a, b in zip(keys, keys[1:]):
            if a[3] == b[3]:
                continue
            n = max(1, round((b[0] - a[0]) * num / den))
            lines += [f"{a[0] + (b[0] - a[0]) * j / n:.4f} {name} aa "
                      f"{key_opacity(keys, a[0] + (b[0] - a[0]) * j / n):.4f};"
                      for j in range(1, n + 1)]
        path = os.path.join(self.work, f"{name.replace('@', '-')}.cmd")
        with open(path, "w", encoding="ascii") as f:
            f.write("\n".join(lines) + "\n")
        return f",sendcmd=f={os.path.basename(path)},{name}=aa={keys[0][3]:.4f}"

    def render_base(self, menu):
        """First frame of the menu -> <id>.base.png (720 x H)."""
        inputs, graph = self.compose(menu)
        out = os.path.join(self.work, f"{menu.id}.base.png")
        tools.run([self.ffmpeg, "-hide_banner", "-nostdin", "-y"] + inputs +
                  ["-filter_complex", graph, "-map", "[out]", "-frames:v", "1",
                   "-update", "1", out],
                  cwd=self.work, log=os.path.join(self.logs, f"menu-{menu.id}-base.log"),
                  what=f"ffmpeg (menu {menu.id} background)", timeout=600)
        return out

    def prepare(self, menu):
        """Everything needed to preview or encode `menu`."""
        geoms = self.layout(menu)
        base = self.render_base(menu)
        canvas = self.highlight_canvas(geoms)
        hl = os.path.join(self.work, f"{menu.id}.highlight.png")
        sel = os.path.join(self.work, f"{menu.id}.select.png")
        png4.write_indexed_png(hl, canvas, [(0, 0, 0, 0), png4.parse_color(menu.highlight_color)])
        png4.write_indexed_png(sel, canvas, [(0, 0, 0, 0), png4.parse_color(menu.select_color)])
        normal = None
        if menu.normal_color:
            # the same shapes in the "normal" colour: the subpicture shown on
            # every button that is not selected (a DVD player swaps in the
            # highlight / select colours inside the selected button)
            normal = os.path.join(self.work, f"{menu.id}.normal.png")
            png4.write_indexed_png(normal, canvas, [(0, 0, 0, 0), png4.parse_color(menu.normal_color)])
        return MenuAssets(menu.id, base, hl, sel, geoms, normal_png=normal)

    def buttons_json(self, assets):
        """A record of the menu's buttons as the disc gets them: areas,
        arrow keys, actions (<id>.buttons.json in the work folder)."""
        path = os.path.join(self.work, f"{assets.menu_id}.buttons.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"menu": assets.menu_id, "normal": assets.normal_png is not None,
                       "buttons": [{"id": g.id, "rect": list(g.rect), "nav": g.nav, "auto": g.auto,
                                    "action": g.action} for g in assets.buttons]}, f, indent=1)
        return path

    def menu_duration(self, menu):
        return menu_seconds(menu, self._probe, self.longest)

    def encode(self, menu, assets, on_progress=None):
        """Encode the still menu (looping length); the button subpicture is
        added when the disc is written (videots). A menu that holds its
        picture (`still`) is a short clip whose last picture the player
        holds (§213); one with motion is encoded whole and held at its end
        (§219)."""
        dur = STILL_SECONDS if held_picture(menu) else self.menu_duration(menu)
        num, den = self.disc.fps
        target = "ntsc-dvd" if self.disc.standard == "NTSC" else "pal-dvd"
        a, b = self.disc.aspect.split(":")
        finish = f"scale=out_color_matrix=bt601:out_range=tv,format=yuv420p,setdar={a}/{b}"
        if menu.fade_in:
            # from black, once: the loop point is at the end of the fade or later
            finish = f"fade=t=in:st=0:d={menu.fade_in:.3f}," + finish
        afade = f",afade=t=in:st=0:d={menu.fade_in:.3f}" if menu.fade_in else ""
        if menu.fade_out:
            # to black and silence at the end of its length (DECISIONS §181)
            vout, aout = fade_out_filters(menu, dur)
            finish = vout + finish
            afade += aout
        if menu.background_video or animated(menu):
            # motion menu: draw the menu onto every frame of the video (or of
            # the still background, objects coming in)
            inputs, graph = self.compose(menu, animate=True)
            args = inputs
            n = len([x for x in inputs if x == "-i"])
            graph = graph.replace("[out]", "[menu]") + f";[menu]{finish}[v]"
            vmap, vbps = "[v]", encode.MOTION_MENU_VIDEO_BPS
        else:
            args = ["-loop", "1", "-framerate", f"{num}/{den}", "-t", f"{dur:.3f}",
                    "-i", os.path.basename(assets.base_png)]
            n, graph, vmap, vbps = 1, f"[0:v]{finish}[v]", "[v]", encode.MENU_VIDEO_BPS
        if menu.audio:
            args += ["-i", menu.audio]
            graph += f";[{n}:a:0]aresample=48000{afade},apad[a]"
        elif menu.background_video and self._probe(menu.background_video).get("has_audio"):
            graph += f";[0:a:0]aresample=48000{afade},apad[a]"
        else:
            graph += ";anullsrc=channel_layout=stereo:sample_rate=48000[a]"
        args += ["-filter_complex", graph, "-map", vmap, "-map", "[a]",
                 "-target", target, "-aspect", self.disc.aspect,
                 "-b:v", str(vbps), "-maxrate", "8000000", "-bufsize", "1835008"]
        args += encode._color_args(self.disc)
        args += encode.audio_args("ac3", 192_000)
        raw = os.path.join(self.work, f"{menu.id}.raw.mpg")
        log = os.path.join(self.logs, f"menu-{menu.id}.log")
        if menu.buttons_at_loop:
            # two parts: the intro on its own (a DVD shows buttons for a whole
            # program chain, so they wait in the next one), then the loop
            lp = menu.loop_point
            intro = os.path.join(self.work, f"{menu.id}.intro.mpg")
            encode.run_ffmpeg(args + ["-t", f"{lp:.3f}", os.path.basename(intro)], dur, log,
                              lambda f: on_progress and on_progress(f * lp / dur),
                              cwd=self.work, what=f"ffmpeg (menu {menu.id}, intro)")
            encode.run_ffmpeg(args + ["-ss", f"{lp:.3f}", "-t", f"{dur - lp:.3f}",
                                      os.path.basename(raw)], dur, log, on_progress,
                              cwd=self.work, what=f"ffmpeg (menu {menu.id})")
            pulldown.progressive_program_stream(intro)
            assets.intro_mpg = intro
        else:
            args += ["-t", f"{dur:.3f}"]
            if menu.loop_point:
                # repeats start at a cell boundary, which needs a GOP (VOBU) there
                args += ["-force_key_frames", f"{menu.loop_point:.3f}"]
            encode.run_ffmpeg(args + [os.path.basename(raw)], dur, log, on_progress,
                              cwd=self.work, what=f"ffmpeg (menu {menu.id})")
        # (progressive pictures in an interlaced sequence, as a title's: DECISIONS §196)
        pulldown.progressive_program_stream(raw)
        out = os.path.join(self.work, f"{menu.id}.mpg")
        os.replace(raw, out)
        assets.buttons_json = self.buttons_json(assets)
        assets.mpg = out
        return out

    def encode_transition(self, path, out, on_progress=None):
        """A link transition as a menu video (no buttons): the disc's picture,
        its sound (or silence) in AC-3 like the menus'."""
        info = self._probe(path)
        dur = info["duration"]
        target = "ntsc-dvd" if self.disc.standard == "NTSC" else "pal-dvd"
        graph = f"[0:v:0]{encode.fit_filter(info, self.disc)},format=yuv420p[v]"
        if info.get("has_audio"):
            graph += ";[0:a:0]aresample=48000,apad[a]"
        else:
            graph += ";anullsrc=channel_layout=stereo:sample_rate=48000[a]"
        args = ["-i", path, "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
                "-target", target, "-aspect", self.disc.aspect,
                "-b:v", str(encode.MOTION_MENU_VIDEO_BPS), "-maxrate", "8000000",
                "-bufsize", "1835008"]
        args += encode._color_args(self.disc) + encode.audio_args("ac3", 192_000)
        encode.run_ffmpeg(args + ["-t", f"{dur:.3f}", out], dur,
                          os.path.join(self.logs, f"transition-{os.path.basename(out)}.log"),
                          on_progress, cwd=self.work,
                          what=f"ffmpeg (transition {os.path.basename(path)})")
        pulldown.progressive_program_stream(out)
        return out

    # -- preview -----------------------------------------------------------------
    def preview(self, menu, out_png, button=None, state="highlight", outline=False, every=False):
        """Write a square-pixel PNG of the menu as a viewer would see it.
        every=True shows all buttons in `state` at once (normal / highlight /
        select), to check the highlights of the whole menu."""
        assets = self.prepare(menu)
        ids = [g.id for g in assets.buttons]
        if button is None:
            button = ids[0]
        if button not in ids:
            raise OncemoreError(f"menu {menu.id!r} has no button {button!r} "
                                f"(buttons: {', '.join(ids)})")
        canvas = self.state_canvas(menu, assets.buttons, state, button, every=every, outline=outline)
        color = {"highlight": menu.highlight_color, "select": menu.select_color}.get(state)
        overlay = os.path.join(self.work, f"{menu.id}.preview-overlay.png")
        png4.write_indexed_png(overlay, canvas, self.state_palette(menu, color))
        H = self.disc.height
        flt = (f"[0:v][1:v]overlay=0:0,scale={self.dw}:{H}:flags=lanczos,setsar=1[out]")
        os.makedirs(os.path.dirname(os.path.abspath(out_png)) or ".", exist_ok=True)
        tools.run([self.ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", assets.base_png,
                   "-i", overlay, "-filter_complex", flt, "-map", "[out]", "-frames:v", "1",
                   "-update", "1", os.path.abspath(out_png)],
                  log=os.path.join(self.logs, f"preview-{menu.id}.log"),
                  what="ffmpeg (preview)")
        return {"menu": menu.id, "button": button, "state": state, "path": os.path.abspath(out_png),
                # (the label as drawn: a chapter's name cut with "..." is said in the app; §461)
                "buttons": [{"id": g.id, "rect": list(g.rect), "action": g.action, "nav": g.nav,
                             "label": next((b.label for b in menu.buttons if b.id == g.id), None)}
                            for g in assets.buttons],
                "size": [self.dw, H]}
