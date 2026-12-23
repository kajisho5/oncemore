"""The disc for the web: a folder a browser plays as the disc does.

The menus are pictures (or videos, for motion menus and menus with sound)
with their buttons where they are on the disc and their highlights as
drawn there; the titles are MP4 (H.264 and AAC, 720 lines unless disc.web
says otherwise) with their
chapters and subtitles (WebVTT). A small player (webplayer/) follows the
disc's links: buttons and their arrows, end actions, play all, playlists,
the Menu and Title keys, menu time-outs, link transitions and a title's
angles (an MP4 each, the Angle key going from one to the next). It opens
from the folder itself (index.html, no server) or from any web server.

What a browser cannot do the way a disc does: one sound track per title
(the first), no DVD subpicture colours (subtitles are WebVTT text; picture
subtitles are left out), no buttons over a title.
"""

import dataclasses
import html
import json
import os
import shutil

from . import encode, tools, writes
from .errors import Cancelled
from .menu import STILL_SECONDS, MenuBuilder, animated, display_width, held_picture
from .project import FILM_FPS, output_name

PLAYER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webplayer")
PLAYER_FILES = ("index.html", "player.js", "player.css")
HEIGHT = 720             # the titles' lines unless disc.web.height says (DECISIONS §182)
QUALITY = 21             # x264 CRF unless disc.web.quality says
AUDIO_BPS = 160_000      # AAC unless disc.web.audio_bitrate says
AUDIO = ["-c:a", "aac", "-b:a", "160k", "-ac", "2", "-ar", "48000"]


def audio_args(disc=None):
    """AAC options at the disc's web audio_bitrate (160k: AUDIO)."""
    bps = getattr(disc, "web_audio_bitrate", AUDIO_BPS)
    rate = f"{bps // 1000}k" if bps % 1000 == 0 else str(bps)
    return ["-c:a", "aac", "-b:a", rate, "-ac", "2", "-ar", "48000"]


def height_for(disc, source_height=None):
    """The titles' lines: disc.web.height (720), but 1080 only from a source
    of 1080 lines or more (it is never made bigger than that: a smaller one
    gets 720, as before)."""
    h = getattr(disc, "web_height", HEIGHT)
    if h > HEIGHT and source_height and source_height < h:
        h = HEIGHT
    return h


@dataclasses.dataclass
class WebFrame:
    """Stands in for the Disc when fitting pictures: square pixels, 720 lines."""
    standard: str
    fps: tuple
    width: int
    height: int
    aspect: str
    matrix: str = "bt709"

    @property
    def dar(self):
        a, b = self.aspect.split(":")
        return int(a) / int(b)


def frame_for(disc, aspect=None, height=HEIGHT):
    aspect = aspect or disc.aspect
    a, b = aspect.split(":")
    return WebFrame(disc.standard, disc.fps, round(height * int(a) / int(b) / 2) * 2, height,
                    aspect)


def video_args(fast, crf=QUALITY):
    """x264 options; `crf`: disc.web.quality (a fast build is always 26)."""
    return ["-c:v", "libx264", "-preset", "ultrafast" if fast else "medium",
            "-crf", "26" if fast else str(crf), "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart"]


def source_height(title, info, probes):
    """The most lines of a title's pictures (its clips': the tallest)."""
    if title.clips:
        return max((probes[c.source].get("height") or 0) for c in title.clips) or None
    return info.get("height")


def encode_title(title, info, disc, out, work, fast=False, probes=None, on_progress=None):
    """A title as an MP4: its picture in square pixels, 720 lines (or
    disc.web's height), and its first sound track in stereo AAC."""
    duration = info["duration"]
    probes = dict(probes or {})
    probes.setdefault(title.source, info)
    for c in title.clips:
        probes.setdefault(c.source, encode.probe(c.source))
    frame = frame_for(disc, title.aspect, height_for(disc, source_height(title, info, probes)))
    mode = "pulldown" if title.video_mode == "pulldown" else "progressive"
    if mode == "pulldown":
        frame = dataclasses.replace(frame, fps=FILM_FPS)
    # (the sound is AAC here: its limiter leaves AAC's room, §208)
    plain = dataclasses.replace(title, audio_codec="aac", audio_channels=2,
                                audio_tracks=title.audio_tracks[:1])
    if title.clips:
        inputs, graph, labels = encode.clip_graph(plain, probes, frame, mode)
        maps = ["-filter_complex", graph] + [x for lab in labels for x in ("-map", lab)]
    else:
        extra, agraph, alabels = encode.audio_graph(plain, probes)
        inputs = ["-i", title.source] + extra
        vin = "0:v:0"
        if "still" in info:
            inputs += encode.still_input(info, frame.fps, duration, (frame.width, frame.height))
            vin = f"{inputs.count('-i') - 1}:v:0"
        vf = encode.fit_filter(info, frame, mode=mode, ivtc=encode.is_ivtc(title),
                               **encode.title_fit(title))
        maps = ["-filter_complex", f"[{vin}]{vf},setsar=1,format=yuv420p[v];{agraph}",
                "-map", "[v]", "-map", alabels[0]]
    # (the title's own quality, else the disc's; DECISIONS §338)
    crf = getattr(title, "web_quality", None)
    crf = getattr(disc, "web_quality", QUALITY) if crf is None else crf
    encode.run_ffmpeg(inputs + maps + video_args(fast, crf) +
                      audio_args(disc) + ["-t", f"{duration:.3f}", out],
                      duration, os.path.join(work, "logs", f"web-title-{title.id}.log"),
                      on_progress, cwd=work, what=f"ffmpeg (title {title.id} for the web)")
    return out


def encode_clip(path, info, disc, out, work, fast=False):
    """A link transition: its picture and sound (or silence)."""
    frame = frame_for(disc, height=height_for(disc, info.get("height")))
    vf = encode.fit_filter(info, frame)
    sound = "[0:a:0]aresample=48000,apad[a]" if info.get("has_audio") else \
        "anullsrc=channel_layout=stereo:sample_rate=48000[a]"
    encode.run_ffmpeg(["-i", path, "-filter_complex", f"[0:v:0]{vf},setsar=1,format=yuv420p[v];"
                       f"{sound}", "-map", "[v]", "-map", "[a]"] +
                      video_args(fast, getattr(disc, "web_quality", QUALITY)) + audio_args(disc) +
                      ["-t", f"{info['duration']:.3f}", out], info["duration"],
                      os.path.join(work, "logs", f"web-{os.path.basename(out)}.log"), cwd=work,
                      what=f"ffmpeg (transition {os.path.basename(path)} for the web)")
    return out


def _vtt_time(t):
    ms = int(round(t * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def to_vtt(cues, position="bottom"):
    """Text cues as WebVTT (picture cues are left out)."""
    out = ["WEBVTT", ""]
    for c in cues:
        if not c.lines:
            continue
        top = (c.position or position) == "top"
        out.append(f"{_vtt_time(c.start)} --> {_vtt_time(c.end)}" + (" line:0" if top else ""))
        out += [line.replace("-->", "->") for line in c.lines] + [""]
    return "\n".join(out) + "\n"


def chapters_vtt(title, duration):
    out = ["WEBVTT", ""]
    starts = list(title.chapters) + [duration]
    for k, (a, b) in enumerate(zip(starts, starts[1:]), 1):
        name = (title.chapter_names[k - 1] if k - 1 < len(title.chapter_names) else None) \
            or f"Chapter {k}"
        out += [f"{_vtt_time(a)} --> {_vtt_time(b)}", name, ""]
    return "\n".join(out) + "\n"


class MenuRenderer:
    """Menus as the player shows them: square-pixel pictures (or videos) and
    the button highlights on a transparent picture of the same size."""

    def __init__(self, project, work, out_dir, font, fast, reporter):
        self.p = project
        self.mb = MenuBuilder(project, work, reporter, font=font)
        self.mb.longest = None     # (no DVD file to fit: as long as its music; §317)
        self.out = out_dir
        self.work = work
        self.fast = fast
        self.ffmpeg = tools.find("ffmpeg")
        self.W, self.H = project.disc.width, project.disc.height
        self.dw = display_width(project.disc)

    def _scale_png(self, src, dst, flags):
        tools.run([self.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-y", "-i", src, "-vf",
                   f"scale={self.dw}:{self.H}:flags={flags},setsar=1,format=rgba", "-frames:v",
                   "1", "-update", "1", dst], what="ffmpeg (menu for the web)", timeout=600)
        return dst

    def overlay(self, menu, geoms, state, color, name):
        from . import png4
        canvas = self.mb.state_canvas(menu, geoms, state, every=True)
        src = os.path.join(self.mb.work, f"{menu.id}.web-{name}.png")
        png4.write_indexed_png(src, canvas, self.mb.state_palette(menu, color))
        return self._scale_png(src, os.path.join(self.out, "menus", f"{menu.id}-{name}.png"),
                               "neighbor")

    def video(self, menu, assets, dur):
        """A motion menu, or a still one with sound, as an MP4 of one loop
        (a `still` menu plays it once and holds its last picture, §221)."""
        out = os.path.join(self.out, "menus", f"{menu.id}.mp4")
        num, den = self.p.disc.fps
        finish = f"scale={self.dw}:{self.H}:flags=bicubic,setsar=1,format=yuv420p"
        if menu.fade_in:
            finish = f"fade=t=in:st=0:d={menu.fade_in:.3f}," + finish
        if menu.background_video or animated(menu):
            inputs, graph = self.mb.compose(menu, animate=True)
            graph = graph.replace("[out]", "[menu]") + f";[menu]{finish}[v]"
        else:
            inputs = ["-loop", "1", "-framerate", f"{num}/{den}", "-t", f"{dur:.3f}",
                      "-i", assets.base_png]
            graph = f"[0:v]{finish}[v]"
        n = inputs.count("-i")
        if menu.audio:
            inputs += ["-i", menu.audio]
            graph += f";[{n}:a:0]aresample=48000,apad[a]"
        elif menu.background_video and self.mb._probe(menu.background_video).get("has_audio"):
            graph += ";[0:a:0]aresample=48000,apad[a]"
        else:
            graph += ";anullsrc=channel_layout=stereo:sample_rate=48000[a]"
        encode.run_ffmpeg(inputs + ["-filter_complex", graph, "-map", "[v]", "-map", "[a]"] +
                          video_args(self.fast, self.p.disc.web_quality) +
                          audio_args(self.p.disc) + ["-t", f"{dur:.3f}", out], dur,
                          os.path.join(self.work, "logs", f"web-menu-{menu.id}.log"),
                          cwd=self.mb.work, what=f"ffmpeg (menu {menu.id} for the web)")
        return out

    def render(self, menu):
        assets = self.mb.prepare(menu)
        dur = self.mb.menu_duration(menu)
        k = self.dw / self.W
        entry = {"size": [self.dw, self.H], "duration": round(dur, 3),
                 "highlight": "menus/" + os.path.basename(
                     self.overlay(menu, assets.buttons, "highlight", menu.highlight_color,
                                  "highlight"))}
        if menu.normal_color:
            entry["normal"] = "menus/" + os.path.basename(
                self.overlay(menu, assets.buttons, "normal", None, "normal"))
        if menu.background_video or menu.audio or animated(menu):
            self.video(menu, assets, dur)
            entry["video"] = f"menus/{menu.id}.mp4"
        self._scale_png(assets.base_png, os.path.join(self.out, "menus", f"{menu.id}.png"),
                        "bicubic")
        entry["image"] = f"menus/{menu.id}.png"
        entry.update(still_keys(menu, dur, "video" in entry))
        by_id = {b.id: b for b in menu.buttons}
        entry["buttons"] = []
        for n, g in enumerate(assets.buttons, 1):
            b = by_id.get(g.id)
            x0, y0, x1, y1 = g.rect
            entry["buttons"].append({
                "id": g.id, "number": n + menu.button_offset, "action": g.action,
                "rect": [round(x0 * k), y0, round((x1 + 1) * k), y1 + 1],
                "nav": dict(g.nav), "auto": bool(g.auto),
                **({"override": b.override} if b and b.override else {}),
                **({"subtitle": b.subtitle} if b and b.subtitle is not None else {}),
                **({"transition": transition_file(self.p, b)} if b and b.transition else {})})
        return entry


def still_keys(menu, dur, video):
    """What the player needs to hold a `still` menu (DECISIONS §213, §219,
    §221), as a DVD does: `still`, and with a loop count `hold`, the still
    time of each play (the menu's length, rounded, 1 to 254 s:
    videots.still_time). A menu with no video also gets `clip`, what the disc
    plays before it holds (the one-second clip of a held picture, else the
    menu's length). Nothing for a menu without `still` (its entry is 1.6.12's)."""
    if not menu.still:
        return {}
    keys = {"still": True}
    if menu.loop is not None:
        keys["hold"] = max(1, min(254, round(dur)))
        if not video:
            keys["clip"] = STILL_SECONDS if held_picture(menu) else round(dur, 3)
    return keys


def transition_file(project, button):
    paths = sorted({key[0] for key in project.link_transitions})
    return f"transitions/{paths.index(button.transition) + 1}.mp4"


def disc_title(disc):
    """The web version's page title: the label as written, else the name a
    computer shows, else the volume label (§360)."""
    return disc.written or disc.name or disc.label


def disc_data(project, titles, menus, chapters):
    """What the player needs to know about the disc (window.DISC)."""
    def action(a):
        return a if a else "stop"
    root = project.menus[0].id if project.menus else None
    return {
        "label": project.disc.label,
        # (the page's title: the label as written, not the volume label
        # "DVD_VIDEO" a Japanese one gives; §360)
        "name": disc_title(project.disc),
        "first_play": project.disc.first_play,
        "title_key": project.disc.title_key or (f"menu:{root}" if root else None),
        "root": root,
        "menus": {m.id: dict(menus[m.id], loop=m.loop, loop_point=m.loop_point,
                             end_action=action(m.end_action), remember=m.remember_button,
                             default=m.default_button, prohibit=list(m.prohibit or ()))
                  for m in project.menus},
        "titles": {t.id: dict(titles[t.id], chapters=[round(c, 3) for c in chapters[t.id]],
                              end_action=action(t.end_action),
                              menu_key=t.remote_menu or root,
                              prohibit=list(t.prohibit or ()))
                   for t in project.titles},
        "order": [t.id for t in project.titles],
        "playlists": {pl.id: {"items": [{"title": it.title_id, "first": it.first,
                                         "last": it.last} for it in pl.items],
                              "end_action": action(pl.end_action), "order": pl.order}
                      for pl in project.playlists},
    }


def build_web(project, out_dir, reporter, fast=False, keep_work=False):
    """Write the web version of the disc into out_dir (see the module).

    It is made in a hidden folder beside out_dir that takes its place when
    it is complete: a build stopped half way (the app's Cancel, Ctrl-C) or
    failed leaves the web version made before as it was (DECISIONS §188)."""
    writes.output(out_dir, "web", project)
    tools.require(["ffmpeg", "ffprobe"], need_drawtext=bool(project.menus))
    out_dir = os.path.abspath(out_dir)
    parent, base = os.path.split(out_dir)
    stage = os.path.join(parent, f".{base}.part")
    shutil.rmtree(stage, ignore_errors=True)
    try:
        res = _build_web(project, stage, reporter, fast, keep_work)
    except (Cancelled, KeyboardInterrupt):
        shutil.rmtree(stage, ignore_errors=True)
        raise
    except BaseException as e:
        if not keep_work:               # (a failed build tidies its folder: §198)
            from .build import _remove_on_failure
            _remove_on_failure(stage, e)
        raise
    old = os.path.join(parent, f".{base}.old")
    shutil.rmtree(old, ignore_errors=True)
    if os.path.exists(out_dir):
        os.replace(out_dir, old)
    os.replace(stage, out_dir)
    shutil.rmtree(old, ignore_errors=True)
    return dict(res, web=out_dir, index=os.path.join(out_dir, "index.html"))


def _build_web(project, out_dir, reporter, fast, keep_work):
    from . import build                       # (build imports this module's callers)
    work = os.path.join(out_dir, ".work")
    for d in ("menus", "titles", os.path.join(".work", "logs")):
        os.makedirs(os.path.join(out_dir, d), exist_ok=True)
    reporter.step("probe", "Checking sources")
    infos, plan = build.inspect(project, reporter, bd=True, web=True)
    for w in project.warnings + plan["warnings"]:
        reporter.warn(w)
    probes = plan["_probes"]
    reporter.work("encode", {t.id: infos[t.id]["duration"] * (1 + len(t.angles))
                             for t in project.titles})
    titles, chapters = {}, {}
    for t in project.titles:
        info = infos[t.id]
        reporter.step("encode", f"Encoding title '{t.id}' for the web ({info['duration']:.1f}s)",
                      item=t.id)
        encode_title(t, info, project.disc, os.path.join(out_dir, "titles", f"{t.id}.mp4"),
                     work, fast=fast, probes=probes,
                     on_progress=lambda f, tid=t.id: reporter.progress("encode", f, tid))
        entry = {"src": f"titles/{t.id}.mp4", "duration": round(info["duration"], 3),
                 "subtitles": []}
        # its angles 2, 3, ...: an MP4 each, as the disc encodes them (the
        # title with the angle's picture, as long as the title); the
        # player's Angle key goes from one to the next at the same time (§403)
        if t.angles:
            entry["angles"] = [entry["src"]]
        for k, path in enumerate(t.angles, 2):
            name = f"titles/{t.id}.angle{k}.mp4"
            reporter.step("encode", f"Encoding angle {k} of title '{t.id}' for the web", item=t.id)
            encode_title(dataclasses.replace(t, source=path),
                         dict(probes.get(path) or encode.probe(path), duration=info["duration"]),
                         project.disc, os.path.join(out_dir, name), work, fast=fast, probes=probes)
            entry["angles"].append(name)
        chapters[t.id] = [c for c in t.chapters if c < info["duration"]] or [0.0]
        with open(os.path.join(out_dir, "titles", f"{t.id}.chapters.vtt"), "w",
                  encoding="utf-8") as f:
            f.write(chapters_vtt(dataclasses.replace(t, chapters=chapters[t.id]),
                                 info["duration"]))
        entry["chapters_vtt"] = f"titles/{t.id}.chapters.vtt"
        for j, sub in enumerate(t.subtitles):
            cues = plan["_cues"][(t.id, j)]
            if any(c.image for c in cues):
                reporter.warn(f"title {t.id!r} subtitles[{j}]: picture subtitles are left out "
                              "of the web version")
            name = f"titles/{t.id}.sub{j + 1}.vtt"
            with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
                f.write(to_vtt(cues, sub.position))
            entry["subtitles"].append({"src": name, "lang": sub.lang or "", "default": sub.default})
        titles[t.id] = entry
        if t.buttons:
            reporter.warn(f"title {t.id!r}: its buttons over the picture are left out of the web "
                          "version (it plays without them)")
    if len(project.titles[0].audio_tracks) > 1 or any(len(t.audio_tracks) > 1
                                                      for t in project.titles):
        reporter.warn("the web version has the first sound track of each title only")
    menus = {}
    if project.menus:
        # (the font's own path, as a disc build gives it: the menus link it into
        # their folder, and a name linked in `work` would link to itself there)
        renderer = MenuRenderer(project, work, out_dir, plan["font"], fast, reporter)
        for m in project.menus:
            reporter.step("menu", f"Rendering menu '{m.id}' for the web", item=m.id)
            menus[m.id] = renderer.render(m)
    for k, path in enumerate(sorted({key[0] for key in project.link_transitions}), 1):
        os.makedirs(os.path.join(out_dir, "transitions"), exist_ok=True)
        reporter.step("menu", f"Encoding transition {os.path.basename(path)} for the web")
        encode_clip(path, probes.get(path) or encode.probe(path), project.disc,
                    os.path.join(out_dir, "transitions", f"{k}.mp4"), work, fast=fast)
    data = disc_data(project, titles, menus, chapters)
    with open(os.path.join(out_dir, "disc.js"), "w", encoding="utf-8") as f:
        f.write("window.DISC = " + json.dumps(data, ensure_ascii=False, indent=1) + ";\n")
    for name in PLAYER_FILES:
        shutil.copyfile(os.path.join(PLAYER_DIR, name), os.path.join(out_dir, name))
    # (the page's title before its script runs, as the browser's tab and a
    # bookmark show it; §360)
    index = os.path.join(out_dir, "index.html")
    with open(index, encoding="utf-8") as f:
        page = f.read()
    with open(index, "w", encoding="utf-8") as f:
        f.write(page.replace("<title>Disc</title>",
                             f"<title>{html.escape(disc_title(project.disc))}</title>", 1))
    if not keep_work:
        shutil.rmtree(work, ignore_errors=True)
    size = sum(os.path.getsize(os.path.join(root, f)) for root, _, files in os.walk(out_dir)
               for f in files)
    return {"web": out_dir, "index": os.path.join(out_dir, "index.html"), "bytes": size,
            "titles": len(project.titles), "menus": len(project.menus)}



# --------------------------------------------------------------------------
# one MP4 to share (DECISIONS §200)
# --------------------------------------------------------------------------

def _meta_text(s):
    """A value in an ffmetadata file: = ; # \\ and line breaks escaped."""
    out = str(s).replace("\\", "\\\\")
    for c in "=;#":
        out = out.replace(c, "\\" + c)
    return out.replace("\n", " ")


def ffmetadata(chapters, title=None):
    """An ffmetadata file: the file's title and its chapters, each
    (start, end, name) in seconds; ffmpeg writes them as the MP4's chapter
    atoms (-map_chapters), which players list."""
    out = [";FFMETADATA1"]
    if title:
        out.append(f"title={_meta_text(title)}")
    for start, end, name in chapters:
        out += ["", "[CHAPTER]", "TIMEBASE=1/1000", f"START={int(round(start * 1000))}",
                f"END={int(round(end * 1000))}", f"title={_meta_text(name)}"]
    return "\n".join(out) + "\n"


def title_chapters(title, duration, offset=0.0, joined=False):
    """A title's chapters as (start, end, name) from `offset` on. Alone, a
    chapter is its name or "Chapter n"; joined, the first one is the title's
    name and the others "<title> n" unless they have a name of their own."""
    starts = [c for c in title.chapters if c < duration] or [0.0]
    ends = starts[1:] + [duration]
    out = []
    for k, (a, b) in enumerate(zip(starts, ends), 1):
        own = title.chapter_names[k - 1] if k - 1 < len(title.chapter_names) else None
        if joined:
            name = own or (title.name if k == 1 else f"{title.name} {k}")
        else:
            name = own or f"Chapter {k}"
        out.append((offset + a, offset + b, name))
    return out


def _with_chapters(src, meta, out, work, what):
    """src with the chapters (and title) of the ffmetadata file `meta`."""
    tmp = out + ".part.mp4"
    try:
        encode.run_ffmpeg(["-i", src, "-f", "ffmetadata", "-i", meta, "-map", "0",
                           "-map_metadata", "1", "-map_chapters", "1", "-c", "copy",
                           "-movflags", "+faststart", tmp], None,
                          os.path.join(work, "logs", f"{os.path.basename(out)}-chapters.log"),
                          cwd=work, what=what)
    except BaseException:
        # (failed or stopped: no half of it beside the finished ones; §518)
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    os.replace(tmp, out)


def export_mp4(project, out, reporter, joined=False, title_ids=None, fast=False,
               keep_work=False):
    """The titles as MP4 to share (`oncemore export-mp4`, the app's Build >
    MP4): H.264 and AAC as the web version makes them (disc.web's height,
    quality and sound), with the title's chapters as MP4 chapter atoms.
    joined=False: `out` is a folder with one <title id>.mp4 per title;
    joined=True: `out` is one file of the titles one after another, a
    chapter at each of their chapters. title_ids: those titles, in that
    order (default: all, in the project's order)."""
    from . import build
    tools.require(["ffmpeg", "ffprobe"])
    if joined:
        writes.output(out, "file", name=f"{output_name(project.disc)}.mp4")
        if not os.path.splitext(out)[1]:
            out += ".mp4"       # (-o out/joined: a file players open; §363)
    ids = title_ids or [t.id for t in project.titles]
    by_id = {t.id: t for t in project.titles}
    missing = [i for i in ids if i not in by_id]
    if missing:
        from .errors import OncemoreError
        raise OncemoreError(f"no title {missing[0]!r} in the project",
                            code="no_such_title", params={"title": missing[0]})
    titles = [by_id[i] for i in ids]
    writes.output(out, "file" if joined else "folder", project, () if joined else [f"{i}.mp4" for i in ids])
    out = os.path.abspath(out)
    folder = os.path.dirname(out) if joined else out
    os.makedirs(folder, exist_ok=True)
    work = os.path.join(folder, f".{os.path.basename(out)}.work")
    os.makedirs(os.path.join(work, "logs"), exist_ok=True)
    try:
        reporter.step("probe", "Checking sources")
        infos, plan = build.inspect(project, reporter, bd=True, web=True)
        for w in project.warnings + plan["warnings"]:
            reporter.warn(w)
        probes = plan["_probes"]
        reporter.work("encode", {t.id: infos[t.id]["duration"] for t in titles})
        parts, files = [], []
        for t in titles:
            info = infos[t.id]
            reporter.step("encode", f"Encoding title '{t.id}' as MP4 ({info['duration']:.1f}s)",
                          item=t.id)
            part = os.path.join(work, f"{t.id}.mp4")
            encode_title(t, info, project.disc, part, work, fast=fast, probes=probes,
                         on_progress=lambda f, tid=t.id: reporter.progress("encode", f, tid))
            parts.append((t, part, encode.probe(part)))
        if len(project.titles[0].audio_tracks) > 1 or any(len(t.audio_tracks) > 1
                                                          for t in titles):
            reporter.warn("an MP4 has the first sound track of each title only")
        reporter.step("mux", "Writing the chapters")
        if not joined:
            for t, part, pinfo in parts:
                meta = os.path.join(work, f"{t.id}.ffmeta")
                with open(meta, "w", encoding="utf-8") as f:
                    f.write(ffmetadata(title_chapters(t, pinfo["duration"]), t.name))
                dest = os.path.join(out, f"{t.id}.mp4")
                _with_chapters(part, meta, dest, work, f"ffmpeg (chapters of title {t.id})")
                files.append(dest)
        else:
            chapters, at = [], 0.0
            for t, _, pinfo in parts:
                chapters += title_chapters(t, pinfo["duration"], at, joined=True)
                at += pinfo["duration"]
            whole = os.path.join(work, "joined.mp4")
            _join(parts, whole, work, project.disc, fast, at)
            meta = os.path.join(work, "joined.ffmeta")
            with open(meta, "w", encoding="utf-8") as f:
                f.write(ffmetadata(chapters, project.disc.name or project.disc.label))
            _with_chapters(whole, meta, out, work, "ffmpeg (chapters)")
            files.append(out)
    except (Cancelled, KeyboardInterrupt):
        shutil.rmtree(work, ignore_errors=True)
        raise
    except BaseException as e:
        # (as a disc's: a full disk would stay full of what nobody sees; §514)
        if not keep_work:
            build._remove_on_failure(work, e)
        raise
    if not keep_work:
        shutil.rmtree(work, ignore_errors=True)
    return {"mp4": out, "files": files, "titles": len(titles), "joined": joined,
            "bytes": sum(os.path.getsize(f) for f in files)}


def _join(parts, out, work, disc, fast, total):
    """The titles' MP4s one after another: copied when they share their
    picture's size and rate and their sound's rate (the concat demuxer),
    else made again at the first one's size (each fitted with bars)."""
    first = parts[0][2]
    same = all((p.get("width"), p.get("height"), round(float(p.get("fps") or 0), 3),
                p.get("audio_rate")) ==
               (first.get("width"), first.get("height"), round(float(first.get("fps") or 0), 3),
                first.get("audio_rate")) for _, _, p in parts)
    log = os.path.join(work, "logs", "join.log")
    if same:
        lst = os.path.join(work, "join.txt")
        with open(lst, "w", encoding="utf-8") as f:
            for _, part, _ in parts:
                f.write("file '" + part.replace("'", "'\\''") + "'\n")
        encode.run_ffmpeg(["-f", "concat", "-safe", "0", "-i", lst, "-map", "0", "-c", "copy",
                           out], total, log, cwd=work, what="ffmpeg (joining the titles)")
        return
    w, h = first["width"], first["height"]
    fps = first.get("fps") or 25
    rate = fps if not isinstance(fps, float) else f"{fps:.3f}"
    inputs, chains, pieces = [], [], []
    for k, (_, part, _) in enumerate(parts):
        inputs += ["-i", part]
        chains.append(f"[{k}:v:0]scale={w}:{h}:force_original_aspect_ratio=decrease,"
                      f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={rate}[v{k}]")
        chains.append(f"[{k}:a:0]aresample=48000[a{k}]")
        pieces.append(f"[v{k}][a{k}]")
    graph = ";".join(chains) + f";{''.join(pieces)}concat=n={len(parts)}:v=1:a=1[v][a]"
    encode.run_ffmpeg(inputs + ["-filter_complex", graph, "-map", "[v]", "-map", "[a]"] +
                      video_args(fast, getattr(disc, "web_quality", QUALITY)) +
                      audio_args(disc) + [out], total, log, cwd=work,
                      what="ffmpeg (joining the titles)")
