"""The build pipeline: probe -> plan -> menus -> titles -> VIDEO_TS (vtskit) -> (ISO)."""

import dataclasses
import functools
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading

from . import (author, bdmenu, bluray, captions, clips, discimage, encode, h264disc, iso,
               layerbreak, linkfx, lpcmfix, settings, slideshow, space, subtitles, titlebuttons, tools, videots,
               writes)
from . import menu as menu_module
from . import avchd as avchd_out
from ._vendor.bdmvkit import pgs
from ._vendor.vtskit import VtsError
from ._vendor.vtskit.titleset import VOB_FILE_SECTORS
from ._vendor.vtskit import ps as vtskit_ps
from .errors import Cancelled, OncemoreError, ProjectError, ToolFailedError, issue
from .project import (BD_ANGLES, BD_AUDIO_TRACKS, angle_limit, audio_track_limit, button_times,
                      output_name, parse_action, retime_thumbs, title_fps)
from .menu import (MenuBuilder, check_element_fonts, display_width, find_font, link_font,
                   menu_seconds, menu_text)

# DTS without extensions (the source's bitrate is the core's); a DVD takes
# DTS up to 1536 kbit/s (1509.75k "full rate" is the usual)
DTS_PLAIN = ("DTS", "DTS-ES", "DTS 96/24")
# DTS-HD as ffprobe names it, and what a Blu-ray declares it as
DTS_HD = {"DTS-HD MA": "dtshd_ma", "DTS-HD MA + DTS:X": "dtshd_ma",
          "DTS-HD MA + DTS:X IMAX": "dtshd_ma", "DTS-HD HRA": "dtshd"}
DVD_DTS_MAX = 1_536_000
DVD_CHAPTERS = 99          # chapters (parts of title) a DVD title can have


def script_issues(project, bd=False):
    """The navigation scripts compiled where they run (vtskit.lang), so a
    script it cannot take is reported before anything is encoded. A
    Blu-ray has none."""
    used = [a for a in project.actions(scripts=False) if a.startswith("commands:")]
    if not used:
        return []
    if bd:
        return [{"path": "scripts", "message": "navigation scripts (commands:...) are for DVD; "
                                               "a Blu-ray and the web version have none yet"}]
    disc = videots.disc_of(project)
    out = []

    def compile_(where, text, domain, vts):
        try:
            disc.compile(text, domain, vts)
        except (VtsError, ValueError) as e:
            out.append({"path": where, "message": f"the script does not compile: {e}"})

    for m in project.menus:
        for j, b in enumerate(m.buttons):
            if b.action.startswith("commands:"):
                compile_(f"menu {m.id!r}.buttons[{j}]", author.menu_button_command(project, m, b),
                         "vtsm", 1)
        if m.loop is not None and m.end_action.startswith("commands:"):
            compile_(f"menu {m.id!r}.end_action", author.menu_post(project, m), "vtsm", 1)
    for i, t in enumerate(project.titles):
        ends = [t.end_action] + [pl.end_action for pl in project.playlists
                                 if any(it.title_id == t.id for it in pl.items)]
        if any(a.startswith("commands:") for a in ends):
            compile_(f"titles[{i}].end_action", author.end_command(project, t.end_action, t),
                     "vts", t.titleset)
        for j, b in enumerate(t.buttons):
            if b.action.startswith("commands:"):
                compile_(f"titles[{i}].buttons[{j}]", author.title_button_command(project, t, b.action),
                         "vts", t.titleset)
    return out


# a title shorter than this is warned about: over before it is seen (§363)
SHORT_TITLE = 1.0


def source_notes(t, info, probe, where):
    """What a title's source makes of it that is allowed but may not be
    meant, as (warning, its code): a title over in a moment (a source of a
    frame or two), and 5.1 sound mixed to stereo because audio.channels
    was not written (5.1 is chosen, DECISIONS §23). Said, not refused (§363)."""
    out = []
    name = t.name or t.id
    d = info.get("duration")
    if d is not None and d < SHORT_TITLE and not t.slideshow:
        out.append((f"{where}: the title is {d:.2f} s long; it is over before it can be "
                    "seen",
                    {"code": "title_very_short", "params": {"title": name,
                                                            "seconds": f"{d:.2f}"}}))
    if t.audio_codec == "ac3" and t.audio_channels == 2 and not t.audio_channels_given \
            and not t.audio_passthrough and not (t.clips or t.slideshow):
        for j, tr in enumerate(t.audio_tracks):
            streams = probe(tr.source).get("audio") or []
            n = streams[tr.stream].get("channels", 0) if tr.stream < len(streams) else 0
            if n > 2:
                out.append((f"{where}: {os.path.basename(tr.source)} has surround sound "
                            f"({n} channels); it is mixed to stereo (set "
                            f"{where}.audio.channels to 6 for 5.1, or to 2 for stereo)",
                            {"code": "surround_to_stereo", "params": {"title": name, "n": n}}))
                break
    return out


def unreadable(project, probe, angles=True):
    """An issue for each recording, sound and picture of the project that
    ffprobe cannot read, at its place: all of them at once, before anything
    else is said of the media (DECISIONS §514)."""
    places, told, out = [], set(), []
    for i, t in enumerate(project.titles):
        where = f"titles[{i}]"
        if t.slideshow:
            own = [(f"{where}.slideshow.audio", a)
                   for a in t.slideshow.music if t.slideshow.fit_to_audio]
        elif t.clips:
            own = [(f"{where}.clips[{j}].source", c.source) for j, c in enumerate(t.clips)]
        else:
            own = [(f"{where}.source", t.source)]
        have = {path for _, path in own} | {t.source}
        places += own + [(f"{where}.audio_tracks[{j}].source", tr.source)
                         for j, tr in enumerate(t.audio_tracks) if tr.source not in have]
        places += [(f"{where}.angles[{j}]", a) for j, a in enumerate(t.angles if angles else [])]
    for m in project.menus:
        # (the pages of a menu share its files, which are told once)
        for what, path in [(".background", m.background), (".audio", m.audio),
                           (".background_video", m.background_video)] \
                + [(f" button {b.id!r}.transition", b.transition) for b in m.buttons]:
            if path and (m.id.partition("~")[0], path) not in told:
                told.add((m.id.partition("~")[0], path))
                places.append((f"menu {m.id!r}{what}", path))
    for where, path in places:
        try:
            probe(path)
        except ToolFailedError as e:
            if e.code != "cannot_read":
                raise
            out.append(issue(where, f"{e.message} (a copy or a recording that was cut off? copy "
                                    "it again, or use another file)", code=e.code, **e.params))
    return out


def inspect(project, reporter=None, prepare=True, bd=False, web=False, avchd=False,
            capacity=None):
    """Probe every source and plan the bitrate. Used by validate and build.
    With prepare=False slideshows that are not rendered yet are planned from
    their settings instead of being rendered (for a quick status). bd: plan
    for a Blu-ray instead of a DVD; web (with bd): for the web version, which
    plays a title without its buttons over the picture; avchd (with bd): for
    an AVCHD card, a folder like the web version's with the picture capped
    at AVCHD's rate (§243). capacity: a DVD planned for a disc of that many
    bytes instead of its target's (split-disc measures a project that does
    not fit with float("inf"): §305)."""
    tools.require(["ffprobe"])
    issues = []
    infos = {}
    probes = {}
    cues = {}
    warnings = []
    codes = {}           # (a warning's code and values, for the app: §196)

    def probe(path):
        if path not in probes:
            # (the app's check closed: no more files read; DECISIONS §289)
            tools.check_cancelled()
            probes[path] = encode.probe(path)
        return probes[path]

    issues += script_issues(project, bd)
    unread = unreadable(project, probe, not (bd and not web and (avchd or not BD_ANGLES)))
    if unread:
        raise ProjectError("media check failed", issues + unread, code="media_check")
    if not bd:
        for i, pl in enumerate(project.playlists):
            if pl.order != "sequential":
                warnings.append(f"playlists[{i}].order: a DVD plays the items as listed "
                                f"({pl.order} is for Blu-ray and the web version)")
    for i, t in enumerate(project.titles):
        where = f"titles[{i}]"
        if t.slideshow:
            # (fitted to its music: the durations, source and chapters follow it)
            slideshow.apply(t, project.disc_for(t), probe)
            retime_thumbs(project, t)
            if slideshow.overrun(t.slideshow):
                show = t.slideshow
                warnings.append(f"{where}.slideshow: {len(show.slides)} pictures need at least "
                                f"{show.duration:.1f}s; the music ({show.music_length:.1f}s) "
                                "ends before them")
        n = len(t.chapters)
        if not bd and n > DVD_CHAPTERS:
            # a DVD title has at most 99 chapters (a Blu-ray 999)
            if t.slideshow and t.slideshow.advance == "manual":
                issues.append({"path": f"{where}.slideshow",
                               "message": f"a slideshow advanced by hand has at most "
                                          f"{DVD_CHAPTERS} pictures on a DVD (this one has {n}; "
                                          "a Blu-ray takes 999)"})
            else:
                warnings.append(f"{where}: a DVD title has at most {DVD_CHAPTERS} chapters; "
                                f"chapters {DVD_CHAPTERS + 1}-{n} are part of chapter "
                                f"{DVD_CHAPTERS}")
                t.chapters = t.chapters[:DVD_CHAPTERS]
                t.chapter_names = t.chapter_names[:DVD_CHAPTERS]
                t.chapter_posters = t.chapter_posters[:DVD_CHAPTERS]
        if t.slideshow and not prepare and not os.path.isfile(t.source):
            w, h = slideshow.canvas(project.disc_for(t))
            num, den = project.disc.fps
            infos[t.id] = {"duration": t.slideshow.duration, "has_video": True, "width": w,
                           "height": h, "sar": 1, "fps": num / den, "unrendered": True,
                           "audio_streams": 1 if t.slideshow.audio else 0}
            continue
        if t.slideshow:
            slideshow.ensure(t, project.disc_for(t),
                             os.path.join(os.path.dirname(t.source), f"{t.id}.log"), reporter)
        if t.clips:
            info = _clip_info(project, t, probe, issues, where)
        else:
            info = probe(t.source)
            if info.get("duration"):
                retime_thumbs(project, t, info["duration"])
            if not info.get("has_video") and info.get("has_audio"):
                # music: the sound, with a still picture (or black) to look at
                info = encode.sound_only(info, t, project.disc_for(t))
                if not t.picture:
                    # (said, not refused: §363)
                    w = (f"{where}: {os.path.basename(t.source)} has sound and no picture; "
                         "the title shows a black picture (give it a still: "
                         f"{where}.picture, or make it a slideshow)")
                    warnings.append(w)
                    codes[w] = {"code": "sound_only_black", "params": {"title": t.name or t.id}}
            elif t.picture:
                warnings.append(f"{where}.picture: the source has a picture of its own; "
                                "the still is not used")
            if info.get("has_video") and info.get("fps"):
                t.video_mode = encode.video_mode(t, info, project.disc)
        infos[t.id] = info
        for w, c in source_notes(t, info, probe, where):
            warnings.append(w)
            codes[w] = c
        # an HDR recording (a phone's): tone-mapped to SDR, which needs
        # ffmpeg's zscale; without it only its colours are converted (§200)
        hdr = [s for s in ([c.source for c in t.clips if not c.still] or [t.source])
               if not t.slideshow and probe(s).get("hdr")]
        if hdr and t.tone_map and not tools.has_filter("zscale"):
            warnings.append(f"{where}: {os.path.basename(hdr[0])} is HDR video; this ffmpeg "
                            "has no zscale filter (zimg), so it cannot be tone-mapped and "
                            "will look flat on the disc. Install an ffmpeg built with zimg.")
        # (a Blu-ray project's 32 tracks: a DVD or an AVCHD card takes 8; §252)
        most = audio_track_limit("avchd" if avchd else "bluray" if bd and not web else "dvd")
        if len(t.audio_tracks) > most and not (web or t.clips):
            issues.append({"path": f"{where}.audio_tracks",
                           "message": f"{len(t.audio_tracks)} audio tracks; "
                                      f"{'an AVCHD' if avchd else 'a DVD'} title has at most "
                                      f"{most} (a Blu-ray {BD_AUDIO_TRACKS})"})
        t.dts_hd, t.audio_peak_bps = [None] * len(t.audio_tracks), 0
        peaks = [None] * len(t.audio_tracks)
        for j, tr in enumerate(t.audio_tracks):
            have = probe(tr.source).get("audio_streams", 0)
            if tr.stream >= have and not (tr.source == t.source and tr.stream == 0):
                issues.append({"path": f"{where}.audio_tracks[{j}]",
                               "message": f"{os.path.basename(tr.source)} has {have} audio "
                                          f"stream(s); stream {tr.stream} does not exist"})
            elif t.audio_passthrough:
                a = (probe(tr.source).get("audio") or [{}] * (tr.stream + 1))[tr.stream]
                name = "DTS" if t.audio_codec == "dts" else "AC-3"
                # a Blu-ray keeps DTS-HD whole (at 48, 96 or 192 kHz, over its
                # 48 kHz core); elsewhere a DTS source gives its core
                hd = bd and t.audio_codec == "dts" and DTS_HD.get(a.get("profile"))
                multi = t.audio_codec == "dts"        # (DTS: 6 is "5.1 or more")
                if not a.get("codec"):
                    issues.append({"path": f"{where}.audio_tracks[{j}]",
                                   "message": f"{os.path.basename(tr.source)} has no audio "
                                              f"stream to copy (turn off audio.passthrough)"})
                elif t.audio_codec == "dts" and a.get("profile") == "DTS Express":
                    issues.append({"path": f"{where}.audio_tracks[{j}]",
                                   "message": f"{os.path.basename(tr.source)} audio stream "
                                              f"{tr.stream} is DTS Express, which has no DTS "
                                              "core to copy (choose AC-3 or LPCM to encode it)"})
                elif a.get("codec") != t.audio_codec or \
                        a.get("rate") not in ((48000, 96000, 192000) if hd else (48000,)):
                    issues.append({"path": f"{where}.audio_tracks[{j}]",
                                   "message": f"{os.path.basename(tr.source)} audio stream "
                                              f"{tr.stream} is {a.get('codec')} "
                                              f"{a.get('rate')} Hz; only 48 kHz {name} can be "
                                              "copied" + (" (DTS-HD at 96 or 192 kHz too, on a "
                                                          "Blu-ray; choose AC-3 or LPCM to "
                                                          "encode it)"
                                                          if t.audio_codec == "dts" else
                                                          " (turn off audio.passthrough)")})
                elif (a.get("channels") != t.audio_channels) if not multi else \
                        ((a.get("channels") or 0) > 2) != (t.audio_channels > 2):
                    want = a.get("channels") if not multi else \
                        (6 if (a.get("channels") or 0) > 2 else 2)
                    issues.append({"path": f"{where}.audio.channels",
                                   "message": f"the {name} source has {a.get('channels')} "
                                              f"channel(s); set audio.channels to "
                                              f"{want} to copy it"})
                elif hd:
                    rates = encode.audio_rates(tr.source, tr.stream)
                    if not rates:
                        issues.append({"path": f"{where}.audio_tracks[{j}]",
                                       "message": f"{os.path.basename(tr.source)}: the DTS-HD "
                                                  "stream's packets cannot be read"})
                        continue
                    t.dts_hd[j] = (hd, a["rate"])
                    t.audio_bitrate = max(t.audio_bitrate, rates[0])
                    peaks[j] = rates[1]
                elif t.audio_codec == "dts":
                    # (the DTS core is what goes on the disc: DTS-HD extensions
                    # are dropped, encode.DTS_CORE)
                    if a.get("bit_rate") and (a.get("profile") or "DTS") in DTS_PLAIN:
                        t.audio_bitrate = a["bit_rate"]
                    if not bd and t.audio_bitrate > DVD_DTS_MAX:
                        issues.append({"path": f"{where}.audio_tracks[{j}]",
                                       "message": f"{os.path.basename(tr.source)}: DTS at "
                                                  f"{t.audio_bitrate // 1000}k; a DVD takes "
                                                  "DTS up to 1536k"})
                elif a.get("bit_rate"):
                    t.audio_bitrate = max(t.audio_bitrate, a["bit_rate"])
            elif t.audio_channels == 6 and tr.stream == 0 \
                    and 0 < probe(tr.source).get("audio_channels", 0) < 6:
                warnings.append(f"{where}.audio_tracks[{j}]: {os.path.basename(tr.source)} has "
                                f"{probe(tr.source)['audio_channels']} channel(s); the 5.1 "
                                "track will only use the front speakers")
        if any(t.dts_hd):
            # (with DTS-HD the picture leaves room for the sound's peaks:
            # bluray.title_max_bps)
            t.audio_peak_bps = sum(p or t.audio_bitrate for p in peaks)
        if t.audio_codec == "lpcm":
            warnings += _lpcm_notes(t, where, probe, bd, codes, issues)
        if t.captions and bd:
            warnings.append(f"{where}.captions: closed captions are for DVD and are left out here")
        elif t.captions:
            film = t.video_mode == "pulldown" or (not t.transcode and info.get("has_video")
                                                  and encode.is_film(info, project.disc_for(t)))
            if film:
                issues.append({"path": f"{where}.captions",
                               "message": "closed captions need 29.97 fps video; this title is "
                                          "film with 3:2 pulldown (set scan to interlaced)"})
            else:
                try:
                    for note in captions.load(t.captions, t.captions_offset)[1]:
                        warnings.append(f"{where}.captions: {note}")
                except ProjectError as e:
                    issues.append({"path": f"{where}.captions", "message": e.message})
        if t.audio_codec == "dts" and not bd:
            warnings.append(f"{where}.audio.codec: DTS only: a DVD player without a DTS decoder "
                            "plays no sound unless it passes DTS on to an amplifier (DVDs "
                            "normally carry an AC-3 or LPCM track too)")
        # (a Blu-ray's angles: bdmvkit 0.12.0, changed with a short break;
        # an AVCHD card leaves them out, §404; the web version plays each
        # as an MP4 of its own, §403)
        drop = t.angles and bd and not web and (avchd or not BD_ANGLES)
        if drop:
            warnings.append(f"{where}.angles: " + (
                "an AVCHD card leaves angles out" if avchd else
                "this oncemore's bdmvkit writes no Blu-ray angles; they are left out here"))
        elif t.angles and not web:
            most = angle_limit("bluray" if bd else "dvd")
            if len(t.angles) > most:
                issues.append(issue(f"{where}.angles",
                                    f"{len(t.angles)} angles besides the source; "
                                    f"{'a Blu-ray' if bd else 'a DVD'} title has at most {most} "
                                    f"({most + 1} with the source): remove "
                                    f"{len(t.angles) - most}",
                                    code="too_many_angles", n=len(t.angles), max=most))
            if bd and t.remote_menu:
                issues.append(issue(
                    f"{where}.angles",
                    f"a Blu-ray title with angles cannot have a pop-up menu (its buttons "
                    f"would be in angle 1's picture alone): clear the title's Menu-key menu "
                    f"({t.remote_menu}) or its angles",
                    code="bd_angles_popup", title=t.id, menu=t.remote_menu))
        for j, path in enumerate([] if drop else t.angles):
            a = probe(path)
            if web:
                # (the web version plays each angle as an MP4 of its own; §403)
                if not a.get("has_video") or not a.get("duration"):
                    issues.append(issue(f"{where}.angles[{j}]", "no video stream", code="no_video"))
                continue
            if not a.get("has_video") or not a.get("duration"):
                issues.append(issue(f"{where}.angles[{j}]", "no video stream", code="no_video"))
            elif info.get("duration") and a["duration"] < info["duration"] - 0.05:
                issues.append({"path": f"{where}.angles[{j}]",
                               "message": f"{os.path.basename(path)} is {a['duration']:.2f}s, shorter "
                                          f"than the title ({info['duration']:.2f}s); every angle "
                                          "plays as long as the source"})
        warnings += _sound_notes(t, where, probe, codes, info.get("duration"))
        for path in dict.fromkeys([c.source for c in t.clips] if t.clips else [t.source]):
            if path and encode.cut_off(path):
                w = (f"{where}.source: {os.path.basename(path)} is cut off (a copy or a download that stopped): what "
                     "it lacks will be missing on the disc. Copy the file again")
                codes[w] = {"code": "source_cut_off",
                            "params": {"title": t.name or t.id, "file": os.path.basename(path)}}
                warnings.append(w)
        for j, sub in enumerate(t.subtitles):
            cues[(t.id, j)] = []
            try:
                cues[(t.id, j)] = subtitles.shifted(
                    subtitles.load_subtitles(sub.file, project.disc.standard), sub.offset)
            except ProjectError as e:                    # (not a subtitle file it can read; §514)
                issues.append({"path": f"{where}.subtitles[{j}].file", "message": e.message})
                continue
            if not cues[(t.id, j)]:
                warnings.append(f"{where}.subtitles[{j}]: {os.path.basename(sub.file)} has no cues")
        if t.subtitles and not bd:
            need = subtitles.palette_size([(sub.color, cues[(t.id, j)])
                                           for j, sub in enumerate(t.subtitles)],
                                          project.disc.subtitle_style)
            if need > 16:
                issues.append(issue(f"{where}.subtitles",
                                    f"the subtitles use too many text colours ({need} "
                                    "subpicture colours; a DVD title has 16): use fewer",
                                    code="subtitle_colours", n=need))
        if not info.get("has_video"):
            issues.append(issue(f"{where}.source", "no video stream", code="no_video"))
            continue
        if not info.get("duration"):
            issues.append(issue(f"{where}.source", "cannot determine duration",
                                code="no_duration"))
            continue
        if not t.transcode and bd:
            # a Blu-ray H.264 picture is copied; any other is encoded anyway
            # (the setting is about the DVD's MPEG-2 as much)
            why, headers = bd_copy_reasons(project, t, info, not web and not avchd)
            t.bd_copy = not why
            t.bd_headers = t.bd_copy and headers
            room = bluray.title_max_bps(t, bluray.MAX_VIDEO_BPS)
            if t.bd_copy and t.audio_peak_bps and encode.source_video_bps(info, bd=True) > room:
                warnings.append(f"{where}.audio: the copied picture "
                                f"({encode.source_video_bps(info, bd=True) / 1e6:.1f} Mbit/s) and the "
                                f"DTS-HD sound (up to {t.audio_peak_bps / 1e6:.1f}) may be more "
                                "than a player reads; set transcode to encode the picture "
                                f"at up to {room / 1e6:.1f} Mbit/s")
            if why:
                warnings.append(f"{where}.transcode: the picture is encoded for the Blu-ray "
                                f"anyway: {'; '.join(why)}")
        elif not t.transcode:
            def track_bps(tr):
                if t.audio_passthrough:                 # (copied: its own rate)
                    streams = probe(tr.source).get("audio") or [{}]
                    return streams[min(tr.stream, len(streams) - 1)].get("bit_rate") or 448_000
                return 96_000 * t.lpcm_depth if t.audio_codec == "lpcm" else t.audio_bitrate
            audio_bps = sum(track_bps(tr) for tr in t.audio_tracks)
            info = dict(info, gop=encode.longest_gop(t.source))
            reasons = encode.dvd_compliance(info, project.disc_for(t), audio_bps)
            if reasons and t.audio_codec == "lpcm" and t.lpcm_depth == 24 \
                    and t.lpcm_bits == "auto" and not encode.dvd_compliance(
                        info, project.disc_for(t), audio_bps // 24 * 16):
                # (the picture and 24-bit sound are more than a DVD reads,
                # with 16 bits they are not: §222)
                reasons = []
                warnings.append(_lpcm_to_16(t, where, probe, codes, "lpcm_rate_16"))
            for why in reasons:
                issues.append({"path": f"{where}.transcode",
                               "message": f"cannot use the picture as it is: {why}"})
        for j in range(len(t.subtitles)):
            back = subtitles.backwards(t.subtitles[j].file)
            if back:
                warnings.append(f"{where}.subtitles[{j}]: {len(back)} cue(s) end before or as they start (the first "
                                f"at {subtitles._ts(min(back))}) and will not show")
            late = [c for c in cues[(t.id, j)] if c.start >= info["duration"]]
            if late:
                warnings.append(f"{where}.subtitles[{j}]: {len(late)} cue(s) start after the "
                                "end of the video and will not show")
        for j, c in enumerate(t.chapters):
            if c >= info["duration"]:
                issues.append(issue(f"{where}.chapters[{j}]",
                                    f"chapter at {c:.3f}s is beyond the end "
                                    f"({info['duration']:.3f}s)", code="chapter_past_end",
                                    at=round(c, 3), end=round(info["duration"], 3)))
        for j, b in enumerate(t.buttons):
            if bd:
                # (the web version plays the title without them: web.build_web warns)
                if not web:
                    issues.append({"path": f"{where}.buttons",
                                   "message": "buttons over a title are for DVD; a Blu-ray "
                                              "title has none yet"})
                break
            if b.start >= info["duration"]:
                issues.append(issue(f"{where}.buttons[{j}].start",
                                    f"the button starts at {b.start:.3f}s, after the end "
                                    f"({info['duration']:.3f}s)", code="button_past_end",
                                    at=round(b.start, 3), end=round(info["duration"], 3)))
            elif b.end is not None and b.end > info["duration"]:
                warnings.append(f"{where}.buttons[{j}]: ends at {b.end:.3f}s, after the title "
                                f"({info['duration']:.3f}s); shown to its end")
    for i, m in enumerate(project.menus):
        for what, path in (("background", m.background), ("audio", m.audio),
                           ("background_video", m.background_video)):
            if not path:
                continue
            info = probe(path)
            if what == "audio" and not info.get("has_audio"):
                issues.append(issue(f"menu {m.id!r}.audio", "no audio stream", code="no_audio"))
            if what == "background_video" and not (info.get("has_video") and info.get("duration")):
                issues.append(issue(f"menu {m.id!r}.background_video",
                                    "not a video with a known duration", code="not_video"))
    if not bd:
        # (a 16:9 menu's buttons come in a group for each way a player shows
        # the picture, which share the 36 slots; a menu with more keeps the
        # one group 1.6.10 wrote, whose highlights a 4:3 TV shows off the
        # buttons: §213)
        most = videots.menu_buttons_most(project)
        for m in project.menus:
            if len(m.buttons) > most:
                w = (f"menu {m.id!r}: {len(m.buttons)} buttons, more than the {most} a 16:9 DVD "
                     "menu has with highlights for the letterboxed picture, so on a 4:3 TV its "
                     f"highlights will be off the buttons; {most} or fewer buttons a page fixes it")
                codes[w] = {"code": "wide_menu_buttons",
                            "params": {"menu": m.id, "n": len(m.buttons), "max": most}}
                warnings.append(w)
    # (a link transition oncemore makes goes in the DVD's menu file too:
    # as long as a menu at most there, §317)
    for m, b in project.link_effects:
        if not (bd or web) and b.transition_duration > menu_module.MAX_MENU_SECONDS:
            issues.append(issue(f"menu {m.id!r} button {b.id!r}.transition_duration",
                                f"a DVD's link transition is at most "
                                f"{menu_module.MAX_MENU_SECONDS:g} s, as a menu is",
                                code="dvd_menu_too_long", menu=b.id,
                                seconds=round(b.transition_duration, 3)))
    for path in sorted({key[0] for key in project.link_transitions}):
        info = probe(path)
        if not (info.get("has_video") and info.get("duration")):
            issues.append(issue(f"transition {os.path.basename(path)!r}",
                                "a link transition must be a video with a known duration",
                                code="not_video"))
    # (a Blu-ray's menus have no longest, nor the web version's; a DVD's
    # 1800 s, §181, §317)
    longest = None if bd or web else menu_module.MAX_MENU_SECONDS
    for m in project.menus:
        if longest is not None and m.duration and m.duration > longest:
            issues.append(issue(f"menu {m.id!r}.duration",
                                f"a DVD menu is at most {longest:g} s ({m.duration:g} s): every "
                                "menu goes in one file that must stay under 1 GiB; a Blu-ray's "
                                "menus can be longer", code="dvd_menu_too_long",
                                menu=m.id, seconds=round(m.duration, 3)))
            continue
        if m.loop_point and m.loop_point >= menu_seconds(m, probe, longest) - 0.5:
            what = "fade_in" if m.fade_in == m.loop_point else "loop_point"
            name = "the fade-in ending at" if what == "fade_in" else "loop point"
            issues.append({"path": f"menu {m.id!r}.{what}",
                           "message": f"{name} {m.loop_point:.2f}s must be at least 0.5 s "
                                      f"before the end of the menu "
                                      f"({menu_seconds(m, probe, longest):.2f}s)"})
        if m.fade_out and menu_seconds(m, probe, longest) - m.fade_out < m.loop_point:
            # (the fade-out is in the part that repeats; DECISIONS §181)
            issues.append({"path": f"menu {m.id!r}.fade_out",
                           "message": f"the fade-out of {m.fade_out:.2f}s starts before the "
                                      f"loop point {m.loop_point:.2f}s: the menu is "
                                      f"{menu_seconds(m, probe, longest):.2f}s long"})
    if issues:
        raise ProjectError("media check failed", issues, code="media_check")
    transitions = sum(probe(key[0])["duration"] for key in project.link_transitions) \
        + sum(b.transition_duration for _, b in project.link_effects)   # one each (§246)
    menu_total = sum(menu_seconds(m, probe, longest) for m in project.menus) + transitions
    # (motion menus and transitions are encoded at a higher rate than still menus)
    motion_total = sum(menu_seconds(m, probe, longest) for m in project.menus
                       if m.background_video or menu_module.animated(m)) + transitions
    rom = rom_bytes(project)
    font = sub_font = None
    cue_text = "".join("".join(line for c in cs for line in c.lines) for cs in cues.values())
    # the subtitles' own font (disc.subtitle_style.font) must cover the cues,
    # and the disc's font then only the menus (DECISIONS §183)
    own = (project.disc.subtitle_style or {}).get("font")
    if project.menus or cues:
        # (one that cannot be found says where its missing letters are; §359)
        font = menu_module.disc_font(project, menu_text(project), "" if own else cue_text)
    if own and cues:
        try:
            sub_font = find_font(own, cue_text)
        except OncemoreError as e:
            raise OncemoreError(f"disc.subtitle_style.font: {e.message}",
                                hint=e.hint and "drawtext would draw them as empty boxes. Choose "
                                                "a font that covers these characters.",
                                code=e.code, params=e.params) from None
    check_element_fonts(project, font)
    if prepare and project.link_effects:
        _make_link_effects(project, font, bd, probe, reporter)
    if cues and not web:
        warnings += subtitle_fit(project, cues, sub_font or font, bd)
    if not bd:
        # (the menus' one file, said before anything is encoded; §197)
        too_big = menus_estimate(project, probe)
        if too_big:
            raise ProjectError("menu check failed", [too_big], code="menu_check")
        too_long = still_holds(project, probe)
        if too_long:
            raise ProjectError("menu check failed", too_long, code="menu_check")
    if prepare:
        overlapping, placed = menu_checks(project, font)
        if overlapping:
            raise ProjectError("menu check failed", overlapping, code="menu_check")
        warnings += placed
    if bd and not web and bluray.hardware_asked(project.disc):
        warnings += _hardware_notes(project, codes)
    if bd:
        # (a picture used as it is keeps its own rate; the web version is a
        # folder, so nothing has to fit on a disc)
        copied = {t.id: encode.source_video_bps(infos[t.id], bd=True)
                  for t in project.titles if t.bd_copy}
        target = project.disc.bluray_target
        if avchd:
            refused = avchd_out.issues(project, copied)
            if refused:
                raise ProjectError("media check failed", refused, code="media_check")
        folder = web or avchd
        # (a still menu is a clip of one second on a Blu-ray, its picture
        # held: counted as that, not as its time-out, which made each count
        # about 25 MiB at the peak rate; §377)
        bd_menus = transitions + sum(bdmenu.STILL_SECONDS if bdmenu.plays_still(m)
                                     else menu_seconds(m, probe, longest) for m in project.menus)
        plan = _bd_plan(project, infos, copied,
                        float("inf") if folder else bluray.CAPACITY[target],
                        0 if folder else bd_menus, 0 if folder else rom + bluray.black_bytes(project),
                        None if target == "BD50" else "BD50", warnings, codes, probe,
                        max_bps=avchd_out.video_cap(project) if avchd else None)
        plan.update(video_bps=plan["max_bps"],
                    per_title=[copied.get(t.id, plan["max_bps"]) for t in project.titles])
        if folder:
            plan["capacity"] = plan["estimated_bytes"]     # (a folder holds what it needs)
    else:
        # (a picture used as it is keeps its own rate)
        # (24-bit LPCM from lpcm_bits auto goes to 16 bits when the titles
        # would not fit: §222)
        plan = _lpcm_fit(project, lambda: encode.plan_bitrate(
            [(infos[t.id]["duration"], t.audio_bps,
              t.video_bitrate if t.transcode else encode.source_video_bps(infos[t.id]),
              not t.transcode)
             for t in project.titles],
            capacity or project.disc.capacity, menu_total, project.disc.video_bitrate,
            motion_seconds=motion_total, other_bytes=rom,
            bigger=None if project.disc.target == "DVD9" else "DVD9"), probe, warnings)
    plan["font"] = font
    plan["subtitle_font"] = sub_font or font
    plan["warnings"] = warnings + plan["warnings"]
    plan["warning_codes"] = dict(codes, **(plan.get("warning_codes") or {}))
    plan["_probes"] = probes
    plan["_cues"] = cues
    return infos, plan


def _make_link_effects(project, font, bd, probe, reporter):
    """Render the link transitions oncemore makes (transition_effect, §246)
    into the project's cache, unless there already, and give each button
    its video as its `transition` (in the project itself, which the build
    goes on with). bd: drawn on the HD frame (Blu-ray, the web version)."""
    drawn = bdmenu.hd_project(project, probe) if bd else project
    hd = {m.id: m for m in drawn.menus}
    store = os.path.join(settings.cache_dir(project.base_dir), "linkfx")
    for m in project.menus:
        for i, b in enumerate(m.buttons):
            if not b.transition_effect:
                continue
            hb = next(x for x in hd[m.id].buttons if x.id == b.id)
            to = linkfx.target_menu(drawn, hb)
            key = _cache_key("linkfx", {
                "effect": b.transition_effect, "duration": b.transition_duration, "hd": bd,
                "frame": project.disc.bluray_video if bd else None,
                "from": menu_cache_key(drawn, hd[m.id], font),
                "to": to and menu_cache_key(drawn, to, font)})
            out = os.path.join(store, f"{key}.mkv")
            if not os.path.isfile(out):
                if reporter:
                    reporter.step("menu", f"Making transition {b.transition_effect} of menu "
                                          f"'{m.id}' button '{b.id}'", item=m.id)
                linkfx.render(drawn, hd[m.id], hb, out, font)
            m.buttons[i] = dataclasses.replace(b, transition=out)


def _hardware_notes(project, codes):
    """disc.bluray.hardware_encoder asked for (DECISIONS §235): a warning
    when this ffmpeg has no h264_videotoolbox, else one for each title that
    goes on the disc as 1080i, which it cannot make: x264 makes those."""
    if not tools.has_encoder(bluray.HW_ENCODER):
        w = ("disc.bluray.hardware_encoder: this ffmpeg has no hardware H.264 encoder "
             f"({bluray.HW_ENCODER}, a Mac's ffmpeg), so the titles are encoded with x264")
        codes[w] = {"code": "bd_hw_missing", "params": {}}
        return [w]
    out = []
    for i, t in enumerate(project.titles):
        if not t.bd_copy and bluray.hardware_blocked(t, project.disc) == "interlaced":
            w = (f"titles[{i}]: goes on the disc as 1080i, which the hardware encoder cannot "
                 "make, so it is encoded with x264")
            codes[w] = {"code": "bd_hw_interlaced", "params": {"title": t.name or t.id}}
            out.append(w)
    return out


def _lpcm_notes(t, where, probe, bd, codes, issues):
    """An LPCM title's bits and dither (t.lpcm_depth, t.lpcm_dither:
    encode.lpcm_plan, DECISIONS §216, §222). On a DVD, 24 bits that would
    leave the picture less than encode.MIN_VIDEO_BPS of the 9.8 Mbit/s
    (several tracks) are 16 when they came from lpcm_bits auto, with a
    warning, and an issue when 24 was asked for."""
    streams = encode.title_streams(t, probe)
    t.lpcm_depth, t.lpcm_dither, _ = encode.lpcm_plan(t, streams, bd)
    room = encode.MAX_TOTAL_BPS - encode.MIN_VIDEO_BPS
    if bd or t.lpcm_depth != 24 or t.audio_bps <= room:
        return []
    if t.lpcm_bits == 24:
        issues.append(issue(f"{where}.audio.lpcm_bits",
                            f"{len(t.audio_tracks)} 24-bit LPCM tracks need "
                            f"{t.audio_bps / 1e6:.2f} Mbit/s; a DVD allows 9.8 Mbit/s in total "
                            "and video needs at least 1 (set lpcm_bits to 16 or auto)",
                            code="lpcm_rate", n=len(t.audio_tracks),
                            rate=f"{t.audio_bps / 1e6:.2f}"))
        return []
    return [_lpcm_to_16(t, where, probe, codes, "lpcm_rate_16")]


def _lpcm_to_16(t, where, probe, codes, code):
    """A title's 24 bits from lpcm_bits auto written at 16 (dithered unless
    audio.dither is none), and the warning that says why (DECISIONS §216:
    lpcm_fit_16, the titles would not fit; §222: lpcm_rate_16, a DVD's
    picture would have too little of its rate)."""
    t.lpcm_depth = 16
    t.lpcm_dither = encode.lpcm_dither(t, encode.title_streams(t, probe), 16)[0]
    why = ("24-bit LPCM would not let the titles fit on the disc" if code == "lpcm_fit_16"
           else "24-bit LPCM would leave the picture less than the DVD needs of its rate")
    w = (f"{where}.audio: {why}, so the sound is written at 16 bits "
         "(dithered unless audio.dither is none)")
    codes[w] = {"code": code, "params": {"title": t.name or t.id}}
    return w


def _lpcm_fit(project, plan, probe, warnings):
    """plan() for the titles; when it does not fit and some keep a deeper
    source at 24 bits on their own (lpcm_bits auto), those are written at
    16 bits instead and the plan made again, with a warning (DECISIONS
    §216; a DVD too since §222)."""
    try:
        return plan()
    except ProjectError as e:
        auto = [t for t in project.titles if t.audio_codec == "lpcm" and t.lpcm_bits == "auto"
                and t.lpcm_depth == 24]
        if e.code not in ("not_fit", "not_fit_full", "not_fit_copy") or not auto:
            raise
    codes = {}
    for i, t in enumerate(project.titles):
        if any(t is x for x in auto):
            warnings.append(_lpcm_to_16(t, f"titles[{i}]", probe, codes, "lpcm_fit_16"))
    out = plan()
    out["warning_codes"] = dict(codes, **(out.get("warning_codes") or {}))
    return out


def _bd_plan(project, infos, copied, capacity, menu_total, rom, bigger, warnings, codes,
             probe, max_bps=None):
    """bluray.plan for the titles, 24-bit LPCM from lpcm_bits auto going to
    16 bits when they would not fit (_lpcm_fit)."""
    def plan():
        return bluray.plan([(infos[t.id]["duration"], t.audio_bps) +
                            ((copied[t.id],) if t.id in copied else ())
                            for t in project.titles], capacity, menu_total, rom,
                           bigger=bigger, max_bps=max_bps)
    out = _lpcm_fit(project, plan, probe, warnings)
    codes.update(out.pop("warning_codes", None) or {})
    return out


def _sound_notes(t, where, probe, codes, length=None):
    """Warnings about a title's sound settings (DECISIONS §208): settings on
    a title with no sound do nothing, a delay of the title's `length` or
    more moves all of its sound out of it (§316), and a gain after the
    loudness that takes the peaks past full scale is held by the limiter.
    The loudness of disc.audio, which every title with sound takes, is not
    said of a title without (§377). `codes` gets each one's code and values."""
    out = []
    keys = [k for k, on in (("delay_ms", t.audio_delay),
                            ("loudness", t.loudness is not None and not t.loudness_from_disc),
                            ("gain_db", t.audio_gain)) if on]
    if not keys or t.audio_passthrough:
        return out
    if t.clips:
        sound = any(probe(c.source).get("audio_streams", 0) > 0 for c in t.clips if not c.still)
    else:
        sound = any(tr.stream < probe(tr.source).get("audio_streams", 0) for tr in t.audio_tracks)
    name = t.name or t.id
    if not sound:
        w = (f"{where}.audio: the title has no sound, so {', '.join(keys)} "
             f"{'does' if len(keys) == 1 else 'do'} nothing")
        codes[w] = {"code": "sound_none", "params": {"title": name, "keys": ", ".join(keys)}}
        out.append(w)
    elif length and abs(t.audio_delay) / 1000 >= length:
        w = (f"{where}.audio.delay_ms: {t.audio_delay} ms moves the sound out of the title "
             f"({length:.2f}s long), so it has no sound")
        codes[w] = {"code": "sound_shifted_out", "params": {"title": name, "ms": t.audio_delay}}
        out.append(w)
    elif t.loudness is not None and t.audio_gain > -encode.LOUDNESS_TP:
        gain = f"{t.audio_gain:g}"
        w = (f"{where}.audio.gain_db: {gain} dB after the loudness takes the peaks past full "
             "scale, so a limiter holds them under -1 dBFS (the loudest moments come out a "
             "little quieter); for a louder title without that, raise audio.loudness instead")
        codes[w] = {"code": "sound_limited", "params": {"title": name, "gain": gain}}
        out.append(w)
    return out


def _clip_info(project, t, probe, issues, where):
    """The probe-like info of a title made of clips: the clips' lengths
    resolved from their files, the first clip's picture format, and the
    title's chapters (one per clip unless given)."""
    modes = set()
    for j, c in enumerate(t.clips):
        info = probe(c.source)
        cw = f"{where}.clips[{j}]"
        dur = info.get("duration") or 0.0
        if not info.get("has_video"):
            issues.append({"path": f"{cw}.source", "message": "no video stream"})
        elif c.still:
            continue                    # (a picture takes whatever scan its neighbours have)
        elif c.start >= dur > 0:
            issues.append({"path": f"{cw}.in", "message": f"starts after the end of the "
                                                          f"file ({dur:.3f}s)"})
        if info.get("has_video") and info.get("fps"):
            modes.add(encode.video_mode(t, info, project.disc))
    # clips of different kinds are all made progressive, so they can be joined
    t.video_mode = modes.pop() if len(modes) == 1 else "progressive"
    total = clips.apply(project, t, probe)
    # the title's picture format: its first video (pictures have none of their own)
    first = dict(probe(next((c for c in t.clips if not c.still), t.clips[0]).source))
    first.update(duration=total, path=None,
                 has_video=all(probe(c.source).get("has_video") for c in t.clips),
                 has_audio=any(probe(c.source).get("has_audio") for c in t.clips))
    return first


def track_style(project, sub, k=1.0):
    """A subtitle track's style: disc.subtitle_style with the track's own
    over it (DECISIONS §338), its sizes scaled by `k` (a Blu-ray's frame)."""
    style = dict(project.disc.subtitle_style)
    style.update(sub.style or {})
    if k != 1.0:
        for key in ("size", "margin", "outline_width"):
            style[key] = round(style[key] * k)
    return style


def subtitle_fit(project, cues, font, bd):
    """Warnings for subtitle cues too tall or too wide for the picture at
    subtitle_style's size: they are drawn smaller (subtitles.cue_layout;
    DECISIONS §197). `cues`: inspect's {(title id, track): [Cue]}."""
    from . import fontfaces
    disc, k = project.disc, 1.0
    if bd:
        disc = bluray.hd_frame(project.disc)
        k = disc.height / project.disc.height
    try:
        face = fontfaces.font(font) if font else None
    except (OSError, fontfaces.FontError):
        face = None
    out = []
    for i, t in enumerate(project.titles):
        for j, sub in enumerate(t.subtitles):
            style = track_style(project, sub, k)
            small = subtitles.unfit(cues.get((t.id, j)) or [], style, disc.height,
                                    display_width(disc), face, sub.position)
            if small:
                out.append(f"titles[{i}].subtitles[{j}]: {len(small)} cue(s) do not fit on "
                           f"the picture at size {track_style(project, sub)['size']} (the "
                           f"first at {subtitles._ts(small[0].start)}); they are drawn smaller")
    return out


def still_holds(project, probe):
    """Issues for DVD still menus that time out and take their length from
    their video or music: a cell holds 1 to 254 s, and each play holds for
    the menu's length (§213, §219). A length given in the project is
    checked when it is read."""
    out = []
    for m in project.menus:
        if m.still and m.loop is not None and not m.duration and not m.page_of \
                and (m.background_video or m.audio):
            seconds = menu_seconds(m, probe)
            if round(seconds) > 254:
                out.append(issue("menus", f"menu {m.id!r}: a still menu that times out holds "
                                 f"at most 254 s at a time ({seconds:g} s); give it more "
                                 "plays (loop), or a shorter duration, instead",
                                 code="still_too_long", seconds=round(seconds, 3)))
    return out


def menus_estimate(project, probe):
    """An issue when the menus and link transitions would be more than the
    one file a DVD keeps them in (menu_vob_fits, which the build checks
    once they are encoded): the motion menus and transitions at the rate
    they are encoded at, every menu's sound, and nothing for a still
    menu's picture (it is far smaller). None when they fit (DECISIONS §197)."""
    rate = (1 + encode.MUX_OVERHEAD) / 8
    total = sum(probe(key[0])["duration"] for key in project.link_transitions) \
        * (encode.MOTION_MENU_VIDEO_BPS + encode.MENU_AUDIO_BPS) * rate
    for m in project.menus:
        motion = bool(m.background_video or menu_module.animated(m))
        bps = encode.MENU_AUDIO_BPS + (encode.MOTION_MENU_VIDEO_BPS if motion else 0)
        total += (menu_module.STILL_SECONDS if menu_module.held_picture(m)
                  else menu_seconds(m, probe)) * bps * rate
    limit = VOB_FILE_SECTORS * 2048
    if total <= limit:
        return None
    return issue("menus", f"the menus and link transitions would be about "
                          f"{total / 2**20:.0f} MiB; a DVD keeps them in one file of at most "
                          f"{limit / 2**20:.0f} MiB (make the motion menus shorter, or give a "
                          "long piece of music to a still menu)", code="menus_too_big",
                 mib=round(total / 2**20), max=round(limit / 2**20))


def button_overlaps(project, font=None):
    """Issues for menu buttons whose areas overlap: the remote could not
    tell them apart, and making the menu refuses them. Found here, with the
    menus laid out as the build lays them out, so Check reports them and a
    build stops before anything is encoded."""
    return menu_checks(project, font)[0]


def title_safe(W, H):
    """The title-safe area of a W x H menu, (x0, y0, x1, y1) half-open: 10 %
    in from each edge, where a TV is sure to show text (DECISIONS §197)."""
    return round(W * 0.1), round(H * 0.1), W - round(W * 0.1), H - round(H * 0.1)


def menu_checks(project, font=None):
    """(issues, warnings) of the menus laid out as the build lays them out:
    buttons that overlap (button_overlaps), and texts and buttons drawn
    partly or wholly off the picture, which is cut (any menu), or outside
    the title-safe area (a menu laid out by hand; the generated ones are
    laid out inside it; DECISIONS §197)."""
    issues, warnings = [], []
    if not project.menus:
        return issues, warnings
    W, H = project.disc.width, project.disc.height
    sx0, sy0, sx1, sy1 = title_safe(W, H)
    work = tempfile.mkdtemp(prefix="oncemore-check-")

    def say(text):
        if text not in warnings:
            warnings.append(text)

    def place(where, what, boxes, cut, safe):
        if cut or any(b[0] < 0 or b[1] < 0 or b[2] > W or b[3] > H for b in boxes):
            say(f"{where}: {what} is drawn partly off the picture ({W} x {H}); "
                "what is past the edge is not shown")
        elif safe and boxes:
            x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
            x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
            if x0 < sx0 or y0 < sy0 or x1 > sx1 or y1 > sy1:
                say(f"{where}: {what} is outside the title-safe area (x {sx0} to {sx1}, "
                    f"y {sy0} to {sy1}); a TV may cut it off")

    def ink(name, text, el):
        """The text's letters (box, cut): cut when none are on the picture
        or they touch its edge."""
        try:
            box = mb.glyphs(name, text, el).bbox()
        except ProjectError:
            box = None
        if box is None:
            return [], True
        if box[0] <= 0 or box[1] <= 0 or box[2] >= W or box[3] >= H:
            return [box], True
        # a word wholly past the edge leaves no ink at it: the same text
        # drawn from the corner has more letters when some were cut
        try:
            ref = mb.glyphs(name + ".ref", text, dataclasses.replace(el, x=0, y=0)).bbox()
        except (ProjectError, TypeError):
            ref = None
        cut = bool(ref) and (box[2] - box[0] < ref[2] - ref[0] - 2
                             or box[3] - box[1] < ref[3] - ref[1] - 2)
        return [box], cut

    def letters(mb):
        """What `ink` asks for, of every menu: each text and label as it
        stands and as drawn from the corner."""
        for m in project.menus:
            for j, t in enumerate(m.texts):
                if t.text.strip() and not mb.turned(t):
                    yield f"{m.id}.text{j}", t.text, t
                    yield f"{m.id}.text{j}.ref", t.text, dataclasses.replace(t, x=0, y=0)
            for b in m.buttons:
                if b.label and not b.image:
                    yield f"{m.id}.{b.id}.label", b.label, b
                    if not mb.turned(b):
                        yield (f"{m.id}.{b.id}.label.ref", b.label,
                               dataclasses.replace(b, x=0, y=0))
    try:
        mb = MenuBuilder(project, work, font=font)
        mb.glyphs_together(letters(mb))     # (one start of ffmpeg, not one each; §481)
        for i, m in enumerate(project.menus):
            pairs = []
            geoms = mb.layout(m, pairs)
            for a, b in pairs:
                issues.append(issue(f"menus[{i}].buttons",
                                    f"menu {m.id!r}: buttons {a!r} and {b!r} overlap; "
                                    "move them apart", code="buttons_overlap",
                                    menu=m.id, a=a, b=b))
            where, safe = f"menu {m.id!r}", not m.generated
            for j, t in enumerate(m.texts):
                if not t.text.strip() or mb.turned(t):
                    continue
                boxes, cut = ink(f"{m.id}.text{j}", t.text, t)
                place(where, f"text {j + 1} ({t.text.splitlines()[0][:20]!r})", boxes,
                      cut or t.x < 0 or t.y < 0, safe)
            for b, g in zip(m.buttons, geoms):
                what = f"button {b.id!r}"
                if mb.turned(b):
                    x0, y0, x1, y1 = g.rect
                    place(where, what, [(x0, y0, x1 + 1, y1 + 1)], False, safe)
                    continue
                boxes, cut = [], False
                if b.highlight == "drawn" and b.area:
                    a = b.area
                    boxes.append((a.x, a.y, a.x + a.w, a.y + a.h))
                if b.image:
                    _, h, sw = mb.image_box(m.id, b)
                    boxes.append((b.x, b.y, b.x + sw, b.y + h))
                elif b.label:
                    got, cut = ink(f"{m.id}.{b.id}.label", b.label, b)
                    boxes += got
                if b.thumb:
                    t = b.thumb
                    boxes.append((t.x, t.y, t.x + t.w, t.y + t.h))
                place(where, what, boxes, cut or b.x < 0 or b.y < 0, safe)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return issues, warnings


def summary(project, infos, plan):
    return {
        "disc": {"label": project.disc.label, "standard": project.disc.standard,
                 "aspect": project.disc.aspect, "target": project.disc.target,
                 "first_play": project.disc.first_play},
        "titles": [{"id": t.id, "number": t.number, "name": t.name, "source": t.source,
                    "duration": round(infos[t.id]["duration"], 3),
                    "input": f"{infos[t.id]['width']}x{infos[t.id]['height']}"
                             f"@{float(infos[t.id]['fps'] or 0):.3f}",
                    "chapters": t.chapters, "audio": t.audio_codec,
                    "audio_channels": t.audio_channels, "aspect": t.aspect,
                    "scan": t.video_mode,
                    "titleset": t.titleset, "global_number": t.global_number,
                    "video_bps": dict(zip([x.id for x in project.titles],
                                          plan.get("per_title", []))).get(t.id),
                    "audio_bps": t.audio_bps, "end_action": t.end_action,
                    "audio_tracks": [{"source": a.source, "stream": a.stream, "lang": a.lang}
                                     for a in t.audio_tracks],
                    "clips": [{"source": c.source, "in": c.start, "out": c.end,
                               "duration": round(c.duration or 0.0, 6)} for c in t.clips],
                    "subtitles": [{"file": u.file, "lang": u.lang, "default": u.default,
                                   "cues": len(plan.get("_cues", {}).get((t.id, j), []))}
                                  for j, u in enumerate(t.subtitles)]}
                   for t in project.titles],
        "menus": [{"id": m.id, "number": m.number, "generated": m.generated,
                   "buttons": [{"id": b.id, "label": b.label, "action": b.action}
                               for b in m.buttons]}
                  for m in project.menus],
        "font": plan.get("font"),
        "video_bps": plan["video_bps"],
        "estimated_bytes": plan["estimated_bytes"],
        "capacity_bytes": plan["capacity"],
        "total_seconds": round(plan["total_seconds"], 3),
        "warnings": list(project.warnings) + plan["warnings"],
        # (the code and values of a warning the app says in its own language)
        "warning_codes": dict(plan.get("warning_codes") or {}),
        "budget": budget(project, infos, plan),
    }


def budget(project, infos, plan):
    """Where the disc's space goes, before anything is encoded: each title's
    length (and start, the titles one after another), video and audio rates
    and bytes, the menus, the disc's own files, and what is left."""
    b = plan.get("budget") or {"titles": [0] * len(project.titles), "menus": 0, "other": 0}
    rates = plan.get("per_title") or [plan["video_bps"]] * len(project.titles)
    titles, start = [], 0.0
    for t, v, n in zip(project.titles, rates, b["titles"]):
        # (`start`: where the title begins with the titles one after another
        # in the project's order, the timeline of the planned rates: §250)
        d = infos[t.id]["duration"]
        titles.append({"id": t.id, "name": t.name, "seconds": round(d, 3), "start": round(start, 3),
                       "video_bps": v, "audio_bps": t.audio_bps, "bytes": n})
        start += d
    used = sum(b["titles"]) + b["menus"] + b["other"]
    return {"titles": titles, "menus": b["menus"], "other": b["other"],
            "free": max(0, plan["capacity"] - used), "capacity": plan["capacity"]}


def add_subtitles(project, title, mpg, plan, work, reporter, cues_id=None):
    """Render the title's SRT tracks and mux them in as subpicture streams:
    (the muxed .mpg, the title's subpicture palette). `cues_id`: the title
    whose cues these are (an angle's stream takes its title's)."""
    cues_id = cues_id or title.id
    subdir = os.path.join(work, "subs", title.id)
    os.makedirs(subdir, exist_ok=True)
    renderer = subtitles.SubtitleRenderer(project.disc, subdir,
                                          link_font(plan.get("subtitle_font") or plan["font"],
                                                    subdir),
                                          display_width(project.disc),
                                          project.disc.subtitle_style)
    xmls = []
    for j, sub in enumerate(title.subtitles):
        cues = plan["_cues"][(cues_id, j)]
        reporter.step("subtitles", f"Rendering {len(cues)} subtitle(s) for '{title.id}' "
                      f"(stream {j + 1}{', ' + sub.lang if sub.lang else ''})", item=title.id)
        renderer.style = track_style(project, sub)        # (its own over the disc's; §338)
        xmls.append(renderer.stream_xml(cues, sub.lang or "xx", j, sub.position, sub.color,
                                        forced=sub.forced))
    # (a title's subpictures share 16 colours, transparent included: text
    # colours are counted before the build, pictures' own only once drawn)
    if len(renderer.colours) > 15:
        raise ProjectError("media check failed", [{
            "path": f"titles[{project.titles.index(title)}].subtitles",
            "message": f"the subtitles use {len(renderer.colours) + 1} subpicture colours (a DVD "
                       "title has 16): use fewer colours in the subtitle pictures"}])
    return subtitles.mux_streams(mpg, xmls, subdir, project.disc.standard)


# -- encode cache --------------------------------------------------------------
# Encoded titles and menus are kept in <project>/.oncemore-cache/encode, keyed
# by everything that changes their bytes (sources and their mtimes, settings,
# bitrate, ffmpeg version), so a rebuild only encodes what changed.
# (2: a menu's stream is kept without its button subpicture, which vtskit adds)
CACHE_VERSION = 2
# (what 1.6.35 and the engine of rust/ have in the names, whatever library is here: DECISIONS §567)
vtskit_version = "0.7.3"


@functools.lru_cache(maxsize=None)
def _code_signature():
    """The encoding code itself is part of every key: a new oncemore that
    encodes differently never reuses old results."""
    from . import pulldown, project as project_module
    h = hashlib.sha256()
    for mod in (encode, menu_module, lpcmfix, bluray, bdmenu, clips, pulldown, project_module):
        with open(mod.__file__, "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:16]


_tool_version = functools.lru_cache(maxsize=None)(tools.version)


def _file_sig(path):
    try:
        st = os.stat(path)
        return [os.path.realpath(path), st.st_size, int(st.st_mtime)]
    except OSError:
        return [path, None, None]


def _cache_key(kind, payload):
    blob = json.dumps({"v": CACHE_VERSION, "code": _code_signature(), "kind": kind,
                       "ffmpeg": _tool_version("ffmpeg"), "vtskit": vtskit_version,
                       **payload}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:32]


# -- the cache's size (DECISIONS §198) -------------------------------------------
# A job (a build or a transcode) marks the cache as in use while it runs (a
# file in <store>/.running, so a build on the command line and one in the app
# see each other) and records the entries it reads or writes. When a job
# ends and no other is running, the entries used longest ago are removed
# until the cache is under its limit; the entries the job used stay, so one
# disc bigger than the limit is never encoded again from scratch.
_job = threading.local()
_job_serial = iter(range(1, 1 << 62))
RUNNING_DIR = ".running"


def _job_use(path):
    used = getattr(_job, "used", None)
    if used is not None:
        used.add(os.path.basename(path))
    try:
        os.utime(path)                  # (last used: the order entries are removed in)
    except OSError:
        pass


def _pid_alive(pid):
    if pid == os.getpid():
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True
    return True


# The cache marks and image locks this process holds now: one that names
# this process's id and is not among them was left by an earlier process
# that had the same id (a container's process 1 after a crash, or an id the
# system gave out again), so it is stale (DECISIONS §206).
_OWN_MARKS = set()
_OWN_LOCKS = set()


def _held(pid, name, own):
    """Whether the mark `name` of process `pid` belongs to a job running now."""
    if pid == os.getpid():
        return name in own
    return _pid_alive(pid)


def _others_running(store, mine):
    """Whether another job (this process or another) has the cache in use.
    A mark left by a process that is gone is removed."""
    d = os.path.join(store, RUNNING_DIR)
    try:
        names = os.listdir(d)
    except OSError:
        return False
    busy = False
    for n in names:
        if n == mine:
            continue
        try:
            pid = int(n.split("-")[0])
        except ValueError:
            continue
        if _held(pid, n, _OWN_MARKS):
            busy = True
        else:
            try:
                os.remove(os.path.join(d, n))
            except OSError:
                pass
    return busy


def cache_entries(store):
    """[(name, bytes, last used)] of the encode cache's entries."""
    out = []
    try:
        names = os.listdir(store)
    except OSError:
        return out
    for n in names:
        if not n.endswith(".mpg"):
            continue
        try:
            st = os.stat(os.path.join(store, n))
        except OSError:
            continue
        out.append((n, st.st_size, st.st_mtime))
    return out


def prune_cache(store, limit, keep=()):
    """Remove the entries used longest ago until the encode cache holds at
    most `limit` bytes, never one in `keep`. Returns (entries, bytes) removed."""
    if not limit:
        return 0, 0
    entries = cache_entries(store)
    total = sum(e[1] for e in entries)
    removed = [0, 0]
    for name, size, _ in sorted(entries, key=lambda e: e[2]):
        if total <= limit:
            break
        if name in keep:
            continue
        try:
            os.remove(os.path.join(store, name))
        except OSError:
            continue
        total -= size
        removed[0] += 1
        removed[1] += size
    return tuple(removed)


class cache_job:
    """`with cache_job(store):` around a job that reads or writes the encode
    cache: marks it in use, and prunes it to its limit at the end."""

    def __init__(self, store, reporter=None):
        self.store, self.reporter = store, reporter

    def __enter__(self):
        self.outer = getattr(_job, "used", None)
        _job.used = set() if self.outer is None else self.outer
        self.mark = None
        if self.outer is None:
            d = os.path.join(self.store, RUNNING_DIR)
            try:
                os.makedirs(d, exist_ok=True)
                self.mark = f"{os.getpid()}-{threading.get_ident()}-{next(_job_serial)}"
                _OWN_MARKS.add(self.mark)
                open(os.path.join(d, self.mark), "w").close()
            except OSError:
                self.mark = None
        return self

    def __exit__(self, *exc):
        if self.outer is not None:          # (a job inside a job: the outer one prunes)
            return False
        used, _job.used = _job.used, None
        if self.mark:
            _OWN_MARKS.discard(self.mark)
            try:
                os.remove(os.path.join(self.store, RUNNING_DIR, self.mark))
            except OSError:
                pass
        try:
            if not _others_running(self.store, self.mark):
                n, size = prune_cache(self.store, settings.cache_limit_bytes(), keep=used)
                _prune_refs(self.store)
                if n and self.reporter is not None:
                    self.reporter.info(f"Encode cache: removed {n} entr{'y' if n == 1 else 'ies'}"
                                       f" used longest ago ({size / 1e9:.1f} GB) to keep it "
                                       f"under {settings.cache_limit_gb():g} GB")
        except Exception:                   # (tidying never fails a job)
            pass
        return False


def _cache_get(cache, key, dest):
    if not cache:
        return False
    src = os.path.join(cache, key + ".mpg")
    if not os.path.isfile(src):
        return False
    _link_or_copy(src, dest)
    _job_use(src)
    return True


def _cache_put(cache, key, path):
    """Keep `path` as the cache entry `key`. Each writer fills a file of its
    own and renames it into place, so two builds storing the same entry at
    once (the app and the command line) never leave a cut-off one."""
    if cache:
        os.makedirs(cache, exist_ok=True)
        tmp = os.path.join(cache, f"{key}.{os.getpid()}-{threading.get_ident()}.part")
        try:
            _link_or_copy(path, tmp)
            os.replace(tmp, os.path.join(cache, key + ".mpg"))
            _job_use(os.path.join(cache, key + ".mpg"))
        finally:
            if os.path.lexists(tmp):
                os.remove(tmp)


def _link_or_copy(src, dst):
    if os.path.lexists(dst):
        os.remove(dst)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)


def picture_count(mpg):
    """How many pictures an encoded title's program stream has."""
    with vtskit_ps.Mapped(mpg) as data:
        return len(vtskit_ps.scan(data).pictures)


def title_cache_key(project, title, info, vbps, fast):
    disc = project.disc_for(title)
    return _cache_key("title", {
        "source": _file_sig(title.source),
        "clips": [clips.clip_key(c, _file_sig(c.source)) for c in title.clips],
        **clips.picture_key(title),
        "info": {k: info.get(k) for k in (
            "width", "height", "sar", "fps", "duration", "interlaced", "field_order", "frames")},
        "tracks": [(_file_sig(tr.source), tr.stream) for tr in title.audio_tracks],
        "disc": [disc.standard, disc.aspect, disc.width, disc.height],
        "chapters": title.chapters, "vbps": vbps, "fast": fast, "scan": title.video_mode,
        **({"button_times": button_times(title)} if title.buttons else {}),
        "ivtc": encode.is_ivtc(title),
        "audio": [title.audio_codec, title.audio_bitrate, title.audio_channels,
                  title.audio_passthrough],
        **({"dts_hd": title.dts_hd} if any(title.dts_hd) else {}),
        # (LPCM's bits and dither, only when 24 or dithered: §216)
        **({"lpcm": [title.lpcm_depth, title.lpcm_dither]}
           if title.audio_codec == "lpcm" and (title.lpcm_depth != 16 or title.lpcm_dither)
           else {}),
        # (the sound's own settings and an HDR picture's tone mapping, only
        # when there are: other keys stay as they were; DECISIONS §200)
        **({"sound": [title.audio_delay, title.audio_gain, title.loudness]}
           if title.audio_delay or title.audio_gain or title.loudness is not None else {}),
        **({"hdr": [info["hdr"], title.tone_map, tools.has_filter("zscale")]}
           if info.get("hdr") else {}),
        **({"captions": [_file_sig(title.captions), title.captions_offset]}
           if title.captions else {}),
        # (2: a DVD's copied picture has a time for every picture, §541)
        **({} if title.transcode else {"copy": True if project.disc.format == "bluray" else 2}),
        **({"headers": 1} if title.bd_headers else {}),
        # (a sound-only title: the picture shown with it)
        **({"still": _file_sig(info["still"]) if info["still"] else "black"}
           if "still" in info else {})})


def encode_cache_dir(project):
    return os.path.join(settings.cache_dir(project.base_dir), "encode")


def bd_copy_reasons(project, t, info, angles=True):
    """(why a title's own picture cannot go on the Blu-ray as it is, whether
    its headers are to be written as a Blu-ray's: §478); angles: they are
    written too."""
    fps = title_fps(t, project.disc)
    src = dict(info, gop=encode.longest_gop(t.source))
    if src.get("codec") == "h264":
        src["fields"] = bluray.coded_for_fields(t.source)
        if src["fields"] is False:
            src["headers"] = bluray.headers_problem(t.source, fps, project.disc)
    why = bluray.copy_compliance(src, fps, project.disc)
    if t.angles and BD_ANGLES and angles:
        why.append("its angles need their key pictures in the same places")
    return why, src.get("fields") is False and not src.get("headers")


def copy_check(project, title_id):
    """Whether a Blu-ray title's own picture can go on the disc as it is
    ({"copy", "why", "bps"}), asked by its properties before anything is built
    (§478); None for a DVD's and for a title that is not one video."""
    t = next((t for t in project.titles if t.id == title_id), None)
    if t is None:
        raise OncemoreError(f"no title {title_id!r}")
    if project.disc.format != "bluray" or t.clips or t.slideshow:
        return None
    info = encode.probe(t.source)
    if not info.get("has_video") or not info.get("duration"):
        return None
    t = dataclasses.replace(t, transcode=False)
    t.video_mode = encode.video_mode(t, info, project.disc)
    why = bd_copy_reasons(project, t, info)[0]
    return {"copy": not why, "why": why, "bps": encode.source_video_bps(info, bd=True)}


def encode_status(project, fast=False):
    """{title id: True when its encoded picture and sound are in the encode
    cache for the current plan}, without encoding or rendering anything. A
    Blu-ray project's titles are the Blu-ray's (§234)."""
    if project.disc.format == "bluray":
        return _bd_status(project, fast)
    infos, plan = inspect(project, prepare=False)
    cache = encode_cache_dir(project)
    out = {}
    for t, vbps in zip(project.titles, plan["per_title"]):
        if infos[t.id].get("unrendered"):
            out[t.id] = False
            continue
        key = title_cache_key(project, t, infos[t.id], vbps, fast)
        out[t.id] = os.path.isfile(os.path.join(cache, key + ".mpg"))
    return out


def transcode(project, reporter, title_ids=None, fast=False):
    """Encode titles ahead of the build ("transcode now"): the results go to
    the encode cache, where the build finds them. A title stays transcoded
    while its source, its settings and the disc's bitrate plan are the same."""
    unknown = set(title_ids or []) - {t.id for t in project.titles}
    if unknown:
        raise OncemoreError(f"no title {sorted(unknown)[0]!r}")
    with cache_job(encode_cache_dir(project), reporter):
        if project.disc.format == "bluray":
            return _transcode_bluray(project, reporter, title_ids, fast)
        return _transcode(project, reporter, title_ids, fast)


def _transcode(project, reporter, title_ids, fast):
    tools.require(["ffmpeg", "ffprobe"])
    reporter.step("probe", "Checking sources")
    infos, plan = inspect(project, reporter)
    cache = encode_cache_dir(project)
    title_bps = dict(zip([t.id for t in project.titles], plan["per_title"]))
    wanted = [t for t in project.titles if title_ids is None or t.id in title_ids]
    unknown = set(title_ids or []) - {t.id for t in project.titles}
    if unknown:
        raise OncemoreError(f"no title {sorted(unknown)[0]!r}")
    todo = _to_encode(project, infos, title_bps, fast, cache, wanted)
    reporter.work("encode", {t.id: infos[t.id]["duration"] for t in todo})
    sizes = _title_bytes(project, infos, plan)
    space.check([(cache, sum(sizes[t.id] for t in todo), "the encoded titles"),
                 (tempfile.gettempdir(), max([sizes[t.id] for t in todo], default=0),
                  "the title being encoded")], reporter)
    done = {}
    work = tempfile.mkdtemp(prefix="oncemore-transcode-")
    try:
        os.makedirs(os.path.join(work, "logs"))
        for t in wanted:
            key = title_cache_key(project, t, infos[t.id], title_bps[t.id], fast)
            if os.path.isfile(os.path.join(cache, key + ".mpg")):
                _job_use(os.path.join(cache, key + ".mpg"))
                reporter.step("encode", f"Title '{t.id}' already transcoded", item=t.id)
                done[t.id] = "cached"
                continue
            reporter.step("encode", f"Transcoding title '{t.id}' ({infos[t.id]['duration']:.1f}s, "
                          f"{title_bps[t.id] / 1e6:.2f} Mbit/s)", item=t.id)
            out = os.path.join(work, f"{t.id}.mpg")
            encode.encode_title(t, infos[t.id], project.disc_for(t), title_bps[t.id], out, work,
                                two_pass=not fast,
                                on_progress=lambda f, tid=t.id: reporter.progress("encode", f, tid),
                                probes=plan["_probes"])
            if t.audio_codec == "lpcm":
                lpcmfix.fix_file(out)
            encode.check_end(t, infos[t.id], out)
            _cache_put(cache, key, out)
            os.remove(out)
            done[t.id] = "transcoded"
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {"titles": done, "cache": cache}


def menu_cache_key(project, menu, font):
    files = [menu.background, menu.background_video, menu.audio, font] + \
        [b.image for b in menu.buttons] + [b.highlight_image for b in menu.buttons] + \
        [p.file for p in menu.images] + \
        [el.font for el in list(menu.texts) + list(menu.buttons)] + \
        [project.title(b.thumb.title_id).source for b in menu.buttons if b.thumb] + \
        [b.thumb.mask_image for b in menu.buttons if b.thumb and b.thumb.mask_image]
    # a thumbnail shows the clip playing at its time, or a sound title's picture
    thumbs = [[[clips.clip_key(c, _file_sig(c.source)) for c in t.clips],
               _file_sig(t.picture) if t.picture else None] + (
                   [clips.picture_key(t)] if clips.picture_key(t) else [])
              for t in (project.title(b.thumb.title_id) for b in menu.buttons if b.thumb)]
    shown = dataclasses.asdict(menu)
    for b in shown["buttons"]:
        if b.get("transition_effect"):
            # (made from the menus themselves, wherever it was put: §246)
            b.pop("transition")
    # (the Return key is not in the menu's video, and a menu that does not
    # hold keeps the key it had before there was `still`: §213)
    shown.pop("return_to")
    if not shown["still"]:
        shown.pop("still")
    # (nor do menus that do not even their frames, as before §229)
    if not shown["even_frames"]:
        shown.pop("even_frames")
    return _cache_key("menu", {
        "thumbs": thumbs,
        "menu": shown, "files": [_file_sig(f) for f in files if f],
        "disc": [project.disc.standard, project.disc.aspect],
        "titles": {t.id: [t.aspect, t.titleset] for t in project.titles}})


def menu_vob_fits(project, menu_files, transition_files):
    """The menus and link transitions go in one file, VTS_01_0.VOB, which a
    DVD keeps under 1 GiB: said once they are encoded, before the titles
    are (a long motion menu reaches it: about 22 minutes at the motion
    menus' rate; DECISIONS §181)."""
    paths = [p for f in menu_files.values() for p in (f if isinstance(f, tuple) else (f,))]
    size = sum(os.path.getsize(p) for p in paths + list(transition_files.values())
               if os.path.exists(p))
    limit = VOB_FILE_SECTORS * 2048
    if size > limit:
        raise OncemoreError(f"the menus and link transitions are {size / 2**20:.0f} MiB; a DVD "
                            f"keeps them in one file of at most {limit / 2**20:.0f} MiB",
                            hint="Make the motion menus (a background video, or objects that "
                                 "come in) shorter, or give a long piece of music to a still "
                                 "menu.", code="menus_too_big",
                            params={"mib": round(size / 2**20), "max": round(limit / 2**20)})


# -- before a job: what it will encode, and the space it needs (DECISIONS §188) --

def _title_bytes(project, infos, plan):
    """{title id: its bytes on the disc}, the bit budget's, or else the
    estimate shared by length."""
    b = (plan.get("budget") or {}).get("titles")
    if b and len(b) == len(project.titles):
        return {t.id: n for t, n in zip(project.titles, b)}
    total = sum(infos[t.id]["duration"] for t in project.titles) or 1.0
    return {t.id: int(plan["estimated_bytes"] * infos[t.id]["duration"] / total)
            for t in project.titles}


def _to_encode(project, infos, title_bps, fast, cache, titles=None):
    """The titles whose encoded stream is not in the cache (all of them
    without one): [title]. (A Blu-ray's cache key also holds its subtitles'
    pictures, made during the build: its titles all count.)"""
    out = []
    for t in titles if titles is not None else project.titles:
        if cache and title_bps is not None:
            key = title_cache_key(project, t, infos[t.id], title_bps[t.id], fast)
            if os.path.isfile(os.path.join(cache, key + ".mpg")):
                continue
        out.append(t)
    return out


def _plan_job(project, infos, plan, reporter, todo, store, out_dir=None, image_dir=None):
    """Say what is to be encoded (the weights of the app's estimate of the
    time left) and check the free space: the encoded titles in the cache,
    the disc folder, and the image when one is written (beside the folder,
    which is removed after it)."""
    sizes = _title_bytes(project, infos, plan)
    reporter.work("encode", {t.id: infos[t.id]["duration"] * (1 + len(t.angles)) for t in todo})
    needs = [(store, sum(sizes[t.id] * (1 + len(t.angles)) for t in todo), "the encoded titles")]
    if out_dir:
        needs.append((out_dir, plan["estimated_bytes"], "the disc folder"))
    if image_dir:
        needs.append((image_dir, plan["estimated_bytes"], "the disc image"))
    space.check(needs, reporter)


def _remove_on_stop(path):
    """Remove `path` (a build's work folder) when the job was stopped."""
    shutil.rmtree(path, ignore_errors=True)


def _remove_on_failure(path, err):
    """Remove `path` (a build's work folder) after a build failed (DECISIONS
    §198). A program's log the error points to is in it: it is moved to the
    temporary folder first, and the error points there."""
    details = getattr(err, "details", None)
    log = details.get("log") if isinstance(details, dict) else None
    inside = os.path.abspath(path) + os.sep
    if log and os.path.abspath(log).startswith(inside) and os.path.isfile(log):
        try:
            keep = tempfile.mkdtemp(prefix="oncemore-log-")
            dest = os.path.join(keep, os.path.basename(log))
            shutil.copyfile(log, dest)
            details["log"] = dest
        except OSError:
            details.pop("log", None)
    shutil.rmtree(path, ignore_errors=True)


class _ImageLock:
    """One build of an image at a time: a mark beside it (`.NAME.oncemore-
    lock`, the builder's process id) taken before an earlier build's leftovers
    are removed, so a second build of the same image (two command lines, or
    one beside the app) never removes the first one's build folder. A mark
    left by a process that is gone is taken over (DECISIONS §201)."""

    def __init__(self, out_iso):
        d, name = os.path.split(out_iso)
        self.path = os.path.join(d, f".{os.path.splitext(name)[0]}.oncemore-lock")
        self.mine = False

    def __enter__(self):
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    with open(self.path, encoding="utf-8") as f:
                        pid = int(f.read().strip() or 0)
                except (OSError, ValueError):
                    pid = 0
                if pid and _held(pid, os.path.realpath(self.path), _OWN_LOCKS):
                    raise OncemoreError(
                        f"{os.path.basename(self.path)[1:-len('.oncemore-lock')]} is being "
                        "built already (another window or command line)", code="image_busy",
                        params={"name": os.path.basename(self.path)[1:-len(".oncemore-lock")]})
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                continue
            except OSError:
                return self             # (a folder that takes no mark: built as before)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(str(os.getpid()))
            self.mine = True
            _OWN_LOCKS.add(os.path.realpath(self.path))
            return self
        return self

    def __exit__(self, *exc):
        if self.mine:
            _OWN_LOCKS.discard(os.path.realpath(self.path))
            try:
                os.remove(self.path)
            except OSError:
                pass
        return False


def _remove_stale(build_dir, part):
    """What an earlier build of the same image left when it crashed (its
    hidden build folder and partial image), removed before this one starts."""
    shutil.rmtree(build_dir, ignore_errors=True)
    if os.path.lexists(part):
        try:
            os.remove(part)
        except OSError:
            pass


def build(project, out_dir, reporter, fast=False, keep_work=False, work=None, cache=True,
          image_dir=None):
    """Author VIDEO_TS into out_dir. Returns a result dict. With `cache`,
    encoded titles and menus are reused from <project>/.oncemore-cache."""
    writes.output(out_dir, "dvd", project)
    tools.require(list(tools.REQUIRED),
                  need_drawtext=bool(project.menus) or any(t.subtitles for t in project.titles))
    out_dir = os.path.abspath(out_dir)
    own_work = work is None
    work = work or os.path.join(out_dir, ".work")
    os.makedirs(work, exist_ok=True)
    try:
        with cache_job(encode_cache_dir(project), reporter):
            return _build(project, out_dir, reporter, fast, keep_work, work, cache, image_dir)
    except (Cancelled, KeyboardInterrupt):
        _remove_on_stop(work)           # (the cache keeps every title finished)
        raise
    except BaseException as e:
        if own_work and not keep_work:  # (an image build tidies its own folder)
            _remove_on_failure(work, e)
        raise


def _build(project, out_dir, reporter, fast, keep_work, work, cache, image_dir):
    logs = os.path.join(work, "logs")

    reporter.step("probe", "Checking sources")
    infos, plan = inspect(project, reporter)
    for w in project.warnings + plan["warnings"]:
        reporter.warn(w)
    vbps = plan["video_bps"]
    title_bps = dict(zip([t.id for t in project.titles], plan["per_title"]))
    # --no-cache encodes everything again and keeps that (a stale entry is replaced)
    store = encode_cache_dir(project)
    cache = store if cache else None
    reporter.info(f"    video {vbps / 1e6:.2f} Mbit/s average, estimated "
                  f"{plan['estimated_bytes'] / 2**30:.2f} of {plan['capacity'] / 2**30:.2f} GiB")
    _plan_job(project, infos, plan, reporter, _to_encode(project, infos, title_bps, fast, cache),
              store, out_dir, image_dir)

    menu_files = {}
    layouts = {}                  # menu id -> (its buttons' geometry, the canvas of their shapes)
    if project.menus:
        mb = MenuBuilder(project, work, reporter, font=plan["font"])
        reporter.info(f"    menu font: {mb.font() and mb.font_source}")
        for m in project.menus:
            key = menu_cache_key(project, m, plan["font"])
            out = os.path.join(mb.work, f"{m.id}.mpg")
            intro = os.path.join(mb.work, f"{m.id}.intro.mpg")
            if _cache_get(cache, key, out) and \
                    (not m.buttons_at_loop or _cache_get(cache, key + "-intro", intro)):
                reporter.step("menu", f"Menu '{m.id}' unchanged (cached)", item=m.id)
                menu_files[m.id] = (intro, out) if m.buttons_at_loop else out
                # (the buttons are laid out again: the disc gets them from here, not the cache)
                geoms = mb.layout(m)
                layouts[m.id] = (geoms, mb.highlight_canvas(geoms))
                mb.buttons_json(menu_module.MenuAssets(m.id, None, None, None, geoms,
                                                       normal_png=m.normal_color))
                continue
            reporter.step("menu", f"Rendering menu '{m.id}'", item=m.id)
            assets = mb.prepare(m)
            mb.encode(m, assets, lambda f, mid=m.id: reporter.progress("menu", f, mid))
            layouts[m.id] = (assets.buttons, mb.highlight_canvas(assets.buttons))
            _cache_put(store, key, assets.mpg)
            if assets.intro_mpg:
                _cache_put(store, key + "-intro", assets.intro_mpg)
                menu_files[m.id] = (assets.intro_mpg, assets.mpg)
            else:
                menu_files[m.id] = assets.mpg

    transition_files = {}
    for k, path in enumerate(sorted({key[0] for key in project.link_transitions}), 1):
        out = os.path.join(mb.work, f"transition{k}.mpg")
        key = _cache_key("transition", {"file": _file_sig(path),
                                        "disc": [project.disc.standard, project.disc.aspect]})
        name = os.path.basename(path)
        if _cache_get(cache, key, out):
            reporter.step("menu", f"Transition '{name}' unchanged (cached)", item=name)
        else:
            reporter.step("menu", f"Encoding transition '{name}'", item=name)
            mb.encode_transition(path, out, lambda f, n=name: reporter.progress("menu", f, n))
            _cache_put(store, key, out)
        transition_files[path] = out
    menu_vob_fits(project, menu_files, transition_files)

    title_files = {}
    angle_files = {}              # title id -> the streams of its angles 2, 3, ...
    palettes = {}                 # title id -> its subtitles' colours
    os.makedirs(os.path.join(work, "titles"), exist_ok=True)
    for t in project.titles:
        # the title, then each of its angles: the same settings and sound, its
        # own picture, cut to the title's length and to exactly as many
        # frames (what `-t` alone cuts differs by a frame between ffmpeg
        # versions), so that the streams have the same GOPs
        versions = [(t, infos[t.id])]
        for k, path in enumerate(t.angles, 2):
            versions.append((dataclasses.replace(t, id=f"{t.id}-angle{k}", source=path),
                             dict(plan["_probes"].get(path) or encode.probe(path),
                                  duration=infos[t.id]["duration"])))
        frames = None                 # pictures in the title's stream, for its angles
        for v, info in versions:
            out = os.path.join(work, "titles", f"{v.id}.mpg")
            if frames is not None:
                info = dict(info, frames=frames)
            key = title_cache_key(project, v, info, title_bps[t.id], fast)
            if _cache_get(cache, key, out):
                reporter.step("encode", f"Title '{v.id}' unchanged (cached)", item=t.id)
            else:
                reporter.step("encode", f"Encoding title '{v.id}' ({info['duration']:.1f}s, "
                              f"{title_bps[t.id] / 1e6:.2f} Mbit/s, "
                              f"{'1-pass' if fast else '2-pass'})", item=t.id)
                encode.encode_title(v, info, project.disc_for(t), title_bps[t.id], out, work,
                                    two_pass=not fast,
                                    on_progress=lambda f, tid=t.id: reporter.progress("encode", f, tid),
                                    probes=plan["_probes"], frames=info.get("frames"))
                if t.audio_codec == "lpcm":
                    n = lpcmfix.fix_file(out)
                    reporter.debug(f"fixed {n} LPCM packet headers in {v.id}")
                encode.check_end(v, info, out)
                _cache_put(store, key, out)
            if t.subtitles:
                out, palettes[t.id] = add_subtitles(project, v, out, plan, work, reporter, cues_id=t.id)
            if t.buttons:
                reporter.step("subtitles", f"Adding the buttons over '{v.id}'", item=t.id)
                out = titlebuttons.mux(v, out, title_fps(t, project.disc), infos[t.id]["duration"],
                                       project.disc.width, project.disc.height)
            if v is t:
                title_files[t.id] = out
                if t.angles:
                    frames = picture_count(out)
            else:
                angle_files.setdefault(t.id, []).append(out)

    reporter.step("author", "Writing VIDEO_TS (vtskit)")
    for sub in ("VIDEO_TS", "AUDIO_TS"):
        p = os.path.join(out_dir, sub)
        if os.path.isdir(p):
            shutil.rmtree(p)
    # the navigation as dvdauthor's XML: a readable record (nothing runs it)
    with open(os.path.join(work, "navigation.xml"), "w", encoding="utf-8") as f:
        f.write(author.build_xml(project, menu_files, title_files, out_dir, transition_files))
    try:
        videots.write(project, menu_files, title_files, out_dir, transition_files, layouts, palettes,
                      angle_files)
    except VtsError as e:
        raise OncemoreError(f"writing VIDEO_TS: {e}", code="library_failed",
                            params={"library": "vtskit", "detail": str(e)})
    os.makedirs(os.path.join(out_dir, "AUDIO_TS"), exist_ok=True)
    rom = copy_rom_files(project, out_dir)

    size = author.video_ts_size(out_dir) + rom
    if size > project.disc.capacity:
        raise OncemoreError(f"VIDEO_TS and the DVD-ROM files are {size / 2**30:.2f} GiB, larger than "
                            f"{project.disc.target} ({project.disc.capacity / 2**30:.2f} GiB)",
                            hint="Set disc.video_bitrate lower" +
                            (" or use DVD9." if project.disc.target != "DVD9" else "."),
                            code="disc_too_full",
                            params={"gib": f"{size / 2**30:.2f}", "target": project.disc.target,
                                    "max": f"{project.disc.capacity / 2**30:.2f}"})
    result = summary(project, infos, plan)
    result.update({"video_ts": os.path.join(out_dir, "VIDEO_TS"), "bytes": size,
                   "files": sorted(os.listdir(os.path.join(out_dir, "VIDEO_TS")))})
    with open(os.path.join(work, "build.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    if keep_work:
        result["work_dir"] = work
    else:
        shutil.rmtree(work, ignore_errors=True)
    return result


def build_bluray(project, out_dir, reporter, fast=False, keep_work=False, work=None, cache=True,
                 image_dir=None, avchd=False):
    """Write a Blu-ray BDMV folder (and CERTIFICATE) into out_dir: every title
    in HD with its chapters, the project's playlists and "play all", first
    play and the titles' end actions, subtitles as PGS streams, menus as
    interactive titles (DECISIONS §53, §56)."""
    writes.output(out_dir, "bluray", project)
    tools.require(["ffmpeg", "ffprobe"], need_drawtext=bool(project.menus) or
                  any(t.subtitles for t in project.titles))
    out_dir = os.path.abspath(out_dir)
    own_work = work is None
    work = work or os.path.join(out_dir, ".work")
    os.makedirs(os.path.join(work, "logs"), exist_ok=True)
    try:
        with cache_job(encode_cache_dir(project), reporter):
            return _build_bluray(project, out_dir, reporter, fast, keep_work, work, cache,
                                 image_dir, avchd)
    except (Cancelled, KeyboardInterrupt):
        _remove_on_stop(work)
        raise
    except BaseException as e:
        if own_work and not keep_work:
            _remove_on_failure(work, e)
        raise


def _build_bluray(project, out_dir, reporter, fast, keep_work, work, cache, image_dir,
                  avchd=False):
    reporter.step("probe", "Checking sources")
    infos, plan = inspect(project, reporter, bd=True, avchd=avchd)
    warnings = project.warnings + plan["warnings"] + bdmenu.unsupported(project)
    plan["warnings"] = warnings
    for w in warnings:
        reporter.warn(w)
    capacity = float("inf") if avchd else bluray.CAPACITY[project.disc.bluray_target]
    if avchd:
        reporter.info(f"    video up to {plan['max_bps'] / 1e6:.1f} Mbit/s (AVCHD), about "
                      f"{plan['estimated_bytes'] / 2**30:.2f} GiB")
    else:
        reporter.info(f"    video up to {plan['max_bps'] / 1e6:.1f} Mbit/s, at most "
                      f"{plan['estimated_bytes'] / 2**30:.2f} of {capacity / 2**30:.2f} GiB "
                      f"({project.disc.bluray_target})")
    # --no-cache encodes everything again and keeps that (a stale entry is replaced)
    store = encode_cache_dir(project)
    cache = store if cache else None
    _plan_job(project, infos, plan, reporter, _to_encode(project, infos, None, fast, cache),
              store, out_dir, image_dir)
    os.makedirs(os.path.join(work, "titles"), exist_ok=True)
    nav, hd, popups = _bd_popups(project, plan, work, reporter)
    clips, angles = {}, {}
    # (an AVCHD card leaves angles out, and so does a bdmvkit before 0.12.0)
    with_angles = BD_ANGLES and not avchd
    for t in project.titles:
        clips[t.id] = _bd_title(project, t, infos, plan, work, reporter, fast, cache, store,
                                popups, angle_files=angles if with_angles else None)[0]
    menus = {}
    if project.menus:
        for m in hd.menus:
            reporter.step("menu", f"Rendering menu '{m.id}' in HD", item=m.id)
            menus[m.id] = bdmenu.encode_menu(
                hd, m, work, plan["font"], nav.button, plan["max_bps"], fast=fast,
                on_progress=lambda f, mid=m.id: reporter.progress("menu", f, mid))
    transitions = {}
    for k, path in enumerate(sorted({key[0] for key in project.link_transitions}), 1):
        out = os.path.join(work, "titles", f"transition{k}.m2ts")
        name = os.path.basename(path)
        key = _cache_key("bluray-transition", {"file": _file_sig(path), "fps": project.disc.fps,
                                               "frame": project.disc.bluray_video,
            **({"quality": project.disc.bluray_quality}
               if project.disc.bluray_quality != bluray.CRF else {}),
                                               "max_bps": plan["max_bps"], "fast": fast})
        if _cache_get(cache, key, out):
            reporter.step("menu", f"Transition '{name}' unchanged (cached)", item=name)
        else:
            reporter.step("menu", f"Encoding transition '{name}' in HD", item=name)
            bluray.encode_transition(path, plan["_probes"].get(path) or encode.probe(path),
                                     project.disc, plan["max_bps"], out, work, fast=fast,
                                     on_progress=lambda f, n=name: reporter.progress("menu", f, n))
            _cache_put(store, key, out)
        transitions[path] = out
    tails = _bd_black(project, work, reporter, cache, store,
                      avchd_out.video_cap(project) if avchd else None)
    reporter.step("author", "Writing BDMV")
    for sub in ("BDMV", "CERTIFICATE"):
        p = os.path.join(out_dir, sub)
        if os.path.isdir(p):
            shutil.rmtree(p)
    disc = bluray.write_bdmv(project, clips, out_dir, menus,
                             popups={t.id for t in project.titles if t.remote_menu},
                             transitions=transitions, angles=angles, tails=tails)
    rom = 0 if avchd else copy_rom_files(project, out_dir)
    size = sum(os.path.getsize(os.path.join(r, f))
               for r, _, fs in os.walk(os.path.join(out_dir, "BDMV")) for f in fs) + rom
    if size > capacity:
        raise OncemoreError(f"BDMV and the files beside it are {size / 2**30:.2f} GiB, larger than "
                            f"{project.disc.bluray_target} ({capacity / 2**30:.2f} GiB)",
                            hint=_bd_hint(project), code="disc_too_full",
                            params={"gib": f"{size / 2**30:.2f}",
                                    "target": project.disc.bluray_target,
                                    "max": f"{capacity / 2**30:.2f}"})
    result = summary(project, infos, plan)
    result["disc"]["format"] = "bluray"
    result["disc"]["target"] = project.disc.bluray_target
    result.update({"bdmv": os.path.join(out_dir, "BDMV"), "bytes": size,
                   "bd_titles": disc["titles"], "playlists": disc["playlists"]})
    if keep_work:
        result["work_dir"] = work
    else:
        shutil.rmtree(work, ignore_errors=True)
    return result


def _bd_black(project, work, reporter, cache, store, cap=None):
    """{title id: the .m2ts of the black after it} (bluray.encode_black): one
    file for the titles with as many pictures a second and sound tracks."""
    files, out = {}, {}
    for tid, (rate, langs) in bluray.black_titles(project).items():
        like = (rate, len(langs))
        if like not in files:
            path = files[like] = os.path.join(work, "titles", f"black{len(files) + 1}.m2ts")
            key = _cache_key("bluray-black", {
                "fps": rate, "tracks": len(langs), "frame": project.disc.bluray_video,
                "seconds": project.disc.bluray_end_black, "bps": bluray.black_bps(len(langs), cap)})
            if not _cache_get(cache, key, path):
                reporter.step("author", "Making the black after the titles")
                bluray.encode_black(title_fps(project.title(tid), project.disc), len(langs),
                                    project.disc, path, work, cap,
                                    lambda f: reporter.progress("author", f))
                _cache_put(store, key, path)
        out[tid] = files[like]
    return out


# -- a Blu-ray's titles, for the build and for Transcode now (DECISIONS §234) --

def _bd_popups(project, plan, work, reporter, only=None):
    """(nav, hd project, {menu id: pop-up .sup}): the titles' Menu-key menus
    rendered as pop-up menus (`only`: just these menu ids)."""
    nav = bluray.Nav(project) if project.menus else None
    hd = bdmenu.hd_project(project, lambda path: plan["_probes"].get(path)
                           or encode.probe(path)) if project.menus else None
    popups = {}
    for m_id in sorted({t.remote_menu for t in project.titles if t.remote_menu}):
        if only is not None and m_id not in only:
            continue
        # a title's Menu-key menu: its pop-up menu, over the picture
        reporter.step("menu", f"Rendering pop-up menu '{m_id}'", item=m_id)

        def popup_commands(b):
            kind = parse_action(b.action)[0]
            if kind == "angle":
                # (a Blu-ray button cannot change angle, bdmvkit having no command
                # for it: the button closes the pop-up; §403, §410)
                return [bluray.popup_off()]
            stays = kind in ("audio", "subtitle")
            return nav.button(b) + ([bluray.popup_off()] if stays else [])
        popups[m_id] = bdmenu.popup_stream(
            hd, hd.menu(m_id), work, plan["font"], popup_commands,
            bluray.bd_format(project.disc.fps, project.disc)[1])
    return nav, hd, popups


def _bd_hw_key(project, t):
    """The hardware encoder in a Blu-ray title's key, only when it is used
    (other keys stay as they were; §235)."""
    return {"encoder": "videotoolbox"} if bluray.hardware_for(t, project.disc) else {}


def bd_title_key(project, t, info, plan, fast, sups, popup):
    """(the title's peak video rate, the encode cache key of its .m2ts): the
    picture and sound (title_cache_key), the HD frame and quality, and the
    bytes of its subtitle and pop-up streams."""
    vbps = bluray.title_max_bps(t, plan["max_bps"])      # (room for DTS-HD's peaks)
    return vbps, _cache_key("bluray-title", {
        "title": title_cache_key(project, t, info, vbps, fast),
        "frame": project.disc.bluray_video,
        **({"quality": project.disc.bluray_quality}
           if project.disc.bluray_quality != bluray.CRF else {}),
        **_bd_hw_key(project, t),
        "subtitles": [_digest(p) for p in sups],
        **({"popup": _digest(popup)} if popup else {})})


REF_SUFFIX = ".ref"


def bd_ref_key(project, t, info, plan, fast):
    """For a Blu-ray title with subtitles or a pop-up menu, a key made from
    what those streams are drawn from rather than from their bytes (which
    bd_title_key holds, known only once they are drawn); None for a title
    with neither. `<this>.ref` in the encode cache names the title's entry,
    so that encode_status can say it is transcoded without drawing them."""
    if not t.subtitles and not t.remote_menu:
        return None
    vbps = bluray.title_max_bps(t, plan["max_bps"])
    subs = []
    for j, sub in enumerate(t.subtitles):
        cues = plan["_cues"][(t.id, j)]
        subs.append([dataclasses.asdict(sub), _file_sig(sub.file), repr(cues),
                     [_file_sig(c.image) for c in cues if c.image]])
    font = plan.get("subtitle_font") or plan.get("font")
    popup = None
    if t.remote_menu:
        # (its buttons' commands come from the whole project's navigation)
        popup = [menu_cache_key(project, project.menu(t.remote_menu), plan.get("font")),
                 json.dumps(dataclasses.asdict(project), sort_keys=True, default=str)]
    return _cache_key("bluray-title-ref", {
        "title": title_cache_key(project, t, info, vbps, fast),
        "frame": project.disc.bluray_video, "quality": project.disc.bluray_quality,
        **_bd_hw_key(project, t),
        "subtitles": subs, "style": project.disc.subtitle_style,
        "font": _file_sig(font) if font and t.subtitles else None, "popup": popup})


def _bd_note_ref(store, ref, key):
    """Write `<ref>.ref` naming the cache entry `key` (see bd_ref_key)."""
    if not ref or not store:
        return
    try:
        os.makedirs(store, exist_ok=True)
        tmp = os.path.join(store, f"{ref}.{os.getpid()}-{threading.get_ident()}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(key)
        os.replace(tmp, os.path.join(store, ref + REF_SUFFIX))
    except OSError:
        pass                    # (only the status is lost: the build still finds it)


def _bd_ref_target(store, ref):
    """The cache entry `<ref>.ref` names, when that entry is there; else None."""
    try:
        with open(os.path.join(store, ref + REF_SUFFIX), encoding="utf-8") as f:
            key = f.read().strip()
    except OSError:
        return None
    return key if re.fullmatch(r"[0-9a-f]{32}", key) and \
        os.path.isfile(os.path.join(store, key + ".mpg")) else None


def _prune_refs(store):
    """Remove the .ref files whose entry is gone."""
    try:
        names = os.listdir(store)
    except OSError:
        return
    for n in names:
        if n.endswith(REF_SUFFIX) and _bd_ref_target(store, n[:-len(REF_SUFFIX)]) is None:
            try:
                os.remove(os.path.join(store, n))
            except OSError:
                pass


def _bd_title(project, t, infos, plan, work, reporter, fast, cache, store, popups,
              ahead=False, angle_files=None):
    """Encode one Blu-ray title into work/titles/<id>.m2ts, or take it from
    the encode cache. Returns (path, "cached" or "transcoded"). With
    `angle_files` (a dict), its angles are made too (_bd_angles) and put
    there under the title's id."""
    out = os.path.join(work, "titles", f"{t.id}.m2ts")
    sups = bluray_subtitles(project, t, plan, work, reporter) if t.subtitles else []
    popup = popups.get(t.remote_menu)
    how = _bd_encode(project, t, infos[t.id], plan, work, reporter, fast, cache, store, sups,
                     popup, out, ahead, bd_ref_key(project, t, infos[t.id], plan, fast))
    if angle_files is not None and t.angles:
        angle_files[t.id] = _bd_angles(project, t, infos, plan, work, reporter, fast, cache,
                                       store, sups, out, ahead)
    return out, how


def _bd_angles(project, t, infos, plan, work, reporter, fast, cache, store, sups, title_out,
               ahead=False):
    """A Blu-ray title's angles 2, 3, ... (§404), each encoded as the title
    is (the same frame rate, chapter key frames, quality and sound tracks,
    its subtitles muxed in), cut to the title's length and to exactly as
    many pictures as the title's clip has, so that bdmvkit finds their
    pictures starting and ending with angle 1's. Returns their .m2ts."""
    frames = bluray.picture_count(title_out)
    outs = []
    for k, path in enumerate(t.angles, 2):
        v = dataclasses.replace(t, id=f"{t.id}-angle{k}", source=path, remote_menu=None)
        info = dict(plan["_probes"].get(path) or encode.probe(path),
                    duration=infos[t.id]["duration"], frames=frames)
        out = os.path.join(work, "titles", f"{v.id}.m2ts")
        _bd_encode(project, v, info, plan, work, reporter, fast, cache, store, sups, None, out,
                   ahead, None, item=t.id, frames=frames)
        outs.append(out)
    return outs


def _bd_run(project, t, info, vbps, out, work, reporter, fast, plan, sups, popup, frames, item):
    bluray.encode_title(t, info, project.disc, vbps, out, work,
                        fast=fast, probes=plan["_probes"], sups=sups, popup=popup,
                        on_progress=lambda f: reporter.progress("encode", f, item),
                        frames=frames, warn=reporter.warn)


def _bd_encode(project, t, info, plan, work, reporter, fast, cache, store, sups, popup, out,
               ahead, ref, item=None, frames=None):
    """Encode `t` (a title, or one of its angles) into `out`, or take it
    from the encode cache: "cached" or "transcoded"."""
    item = item or t.id
    vbps, key = bd_title_key(project, t, info, plan, fast, sups, popup)
    if _cache_get(cache, key, out):
        reporter.step("encode", f"Title '{t.id}' {'already transcoded' if ahead else 'unchanged (cached)'}",
                      item=item)
        _bd_note_ref(store, ref, key)
        return "cached"
    hw = bluray.hardware_for(t, project.disc)
    reporter.step("encode", f"{'Transcoding' if ahead else 'Encoding'} title '{t.id}' in HD "
                  f"({info['duration']:.1f}s"
                  f"{', picture copied' if t.bd_copy else ''}"
                  f"{', hardware encoder' if hw else ''})", item=item)
    try:
        _bd_run(project, t, info, vbps, out, work, reporter, fast, plan, sups, popup, frames, item)
    except h264disc.CannotCopy as e:
        # (a picture somewhere in it is unlike the first, which inspect read:
        # encoded, at no more than the room the copy was given on the disc)
        reporter.warn(f"title '{t.id}': its picture cannot be used as it is ({e}); it is encoded")
        t = dataclasses.replace(t, bd_copy=False, bd_headers=False)
        vbps = min(vbps, encode.source_video_bps(info, bd=True) or vbps)
        hw = bluray.hardware_for(t, project.disc)
        _bd_run(project, t, info, vbps, out, work, reporter, fast, plan, sups, popup, frames, item)
    if popup:
        bdmenu.patch_ig_stream_type(out)
    if hw:
        slices = bluray.check_hardware_output(t, out, project.disc, vbps)
        if slices is not None and slices < 4:
            reporter.warn(f"title '{t.id}': the hardware encoder wrote {slices} slice(s) a "
                          "picture where x264's Blu-ray settings write 4; most players play it, "
                          "a strict one may not")
    encode.check_end(t, info, out)
    _cache_put(store, key, out)
    _bd_note_ref(store, ref, key)
    return "transcoded"


def _bd_status(project, fast, infos=None, plan=None):
    if infos is None:
        infos, plan = inspect(project, prepare=False, bd=True)
    store = encode_cache_dir(project)
    out = {}
    for t in project.titles:
        if infos[t.id].get("unrendered"):
            out[t.id] = False
            continue
        ref = bd_ref_key(project, t, infos[t.id], plan, fast)
        if ref:
            out[t.id] = _bd_ref_target(store, ref) is not None
        else:
            key = bd_title_key(project, t, infos[t.id], plan, fast, [], None)[1]
            out[t.id] = os.path.isfile(os.path.join(store, key + ".mpg"))
    return out


def _transcode_bluray(project, reporter, title_ids, fast):
    """Transcode now for a Blu-ray: the titles' .m2ts made as the build
    makes them (subtitles and pop-up menus drawn the same way, so their bytes
    and the key are the same) and kept in the encode cache."""
    wanted = [t for t in project.titles if title_ids is None or t.id in title_ids]
    tools.require(["ffmpeg", "ffprobe"], need_drawtext=any(t.subtitles or t.remote_menu
                                                            for t in wanted))
    reporter.step("probe", "Checking sources")
    infos, plan = inspect(project, reporter, bd=True)
    for w in plan["warnings"]:
        reporter.warn(w)
    store = encode_cache_dir(project)
    status = _bd_status(project, fast, infos, plan)
    todo = [t for t in wanted if not status.get(t.id)]
    sizes = _title_bytes(project, infos, plan)
    reporter.work("encode", {t.id: infos[t.id]["duration"] for t in todo})
    space.check([(store, sum(sizes[t.id] for t in todo), "the encoded titles"),
                 (tempfile.gettempdir(), max([sizes[t.id] for t in todo], default=0),
                  "the title being encoded")], reporter)
    done = {}
    work = tempfile.mkdtemp(prefix="oncemore-transcode-")
    try:
        os.makedirs(os.path.join(work, "logs"))
        os.makedirs(os.path.join(work, "titles"))
        _, _, popups = _bd_popups(project, plan, work, reporter,
                                  only={t.remote_menu for t in wanted if t.remote_menu})
        for t in wanted:
            angle_files = {}
            out, how = _bd_title(project, t, infos, plan, work, reporter, fast, store, store,
                                 popups, ahead=True, angle_files=angle_files if BD_ANGLES else None)
            for path in [out] + angle_files.get(t.id, []):
                os.remove(path)
            done[t.id] = how
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {"titles": done, "cache": store}


def build_avchd(project, out_dir, reporter, fast=False, keep_work=False, cache=True):
    """Write the project for an SD card or a USB stick in the AVCHD layout
    (avchd.py, DECISIONS §243): a Blu-ray's BDMV with the picture capped at
    AVCHD's rate, moved to out_dir/PRIVATE/AVCHD/BDMV under 8.3 names.
    Copy the folder PRIVATE to the root of the card."""
    writes.output(out_dir, "avchd", project)
    out_dir = os.path.abspath(out_dir)
    staging = os.path.join(out_dir, ".bdmv")
    if os.path.isdir(staging):
        shutil.rmtree(staging)
    if project.disc.rom_files:
        reporter.warn("disc.rom_files are not written to an AVCHD card")
    try:
        res = build_bluray(project, staging, reporter, fast=fast, keep_work=keep_work,
                           cache=cache, avchd=True)
        reporter.step("author", "Laying out PRIVATE/AVCHD/BDMV")
        bdmv, size, big = avchd_out.lay_out(os.path.join(staging, "BDMV"), out_dir)
    finally:
        if keep_work:
            shutil.rmtree(os.path.join(staging, "BDMV"), ignore_errors=True)
            shutil.rmtree(os.path.join(staging, "CERTIFICATE"), ignore_errors=True)
        else:
            shutil.rmtree(staging, ignore_errors=True)
    warnings = []
    for path in big:
        w = (f"{path} is 4 GiB or more: an SDHC card (FAT32) cannot hold it; use an SDXC card "
             "(exFAT) or a shorter title")
        reporter.warn(w)
        warnings.append(w)
    res.pop("bdmv", None)
    res["disc"]["format"] = "avchd"
    res["disc"].pop("target", None)
    res.update({"avchd": bdmv, "root": out_dir, "bytes": size,
                "warnings": list(res.get("warnings") or []) + warnings})
    return res


def _digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def bluray_subtitles(project, title, plan, work, reporter):
    """Render a title's subtitle tracks as PGS streams for the HD frame (the
    disc's subtitle style scaled up from its standard). Returns .sup paths."""
    subdir = os.path.join(work, "subs", title.id)
    os.makedirs(subdir, exist_ok=True)
    hd = bluray.hd_frame(project.disc)
    k = hd.height / project.disc.height
    style = dict(project.disc.subtitle_style)
    for key in ("size", "margin", "outline_width"):
        style[key] = round(style[key] * k)
    renderer = subtitles.SubtitleRenderer(hd, subdir,
                                          link_font(plan.get("subtitle_font") or plan["font"],
                                                    subdir),
                                          display_width(hd), style)
    sups = []
    for j, sub in enumerate(title.subtitles):
        cues = plan["_cues"][(title.id, j)]
        reporter.step("subtitles", f"Rendering {len(cues)} subtitle(s) for '{title.id}' "
                      f"(stream {j + 1}{', ' + sub.lang if sub.lang else ''})", item=title.id)
        times = pgs.timeline(cues)
        style = renderer.style = track_style(project, sub, k)   # (its own over the disc's; §338)
        def picture(n, cue):
            # a picture in its own colours (a PGS palette holds 255)
            idx, w, h, x, y, colours = subtitles.reduce_colours(
                renderer.image_rgba(cue, sub.position), hd.width, hd.height, 255,
                alpha_steps=pgs.STEPS)
            return (None if idx is None else (idx, w, h, x, y)), pgs.picture_palette(colours)

        def text(n, rgba):
            cue = cues[n]
            fill = cue.color or sub.color or cue.style_color or style["color"]
            return (pgs.indexed(rgba, hd.width, hd.height), pgs.palette(fill, style["outline"]))
        # (text cues drawn several to an ffmpeg run: §388)
        frames = renderer.draw_all(cues, f"pg{j}", sub.position, text, picture,
                                   min(8, os.cpu_count() or 2))
        pictures = []
        for span, (pic, entries) in zip(times, frames):
            if span is None:
                continue
            pictures.append((span[0], span[1], pic, entries))
        # (a forced track's objects carry PGS's forced flag: bdmvkit 0.10.0, §241)
        sups.append(pgs.write_sup(os.path.join(subdir, f"track{j}.sup"), pictures,
                                  (hd.width, hd.height), **({"forced": True} if sub.forced else {})))
    return sups


def _build_bluray_iso(project, out_iso, reporter, fast=False, keep_work=False, build_dir=None,
                     cache=True):
    """A Blu-ray disc image: the BDMV folder (build_bluray) written as UDF 2.50
    by the built-in writer."""
    out_iso = os.path.abspath(out_iso)
    own_dir = build_dir is None
    if own_dir:
        stem = os.path.splitext(os.path.basename(out_iso))[0]
        build_dir = os.path.join(os.path.dirname(out_iso), f".{stem}.oncemore-build")
    build_dir = os.path.abspath(build_dir)
    disc_dir = os.path.join(build_dir, "disc")
    work = os.path.join(build_dir, ".work")
    part = partial_image(out_iso)
    if own_dir:
        _remove_stale(build_dir, part)
    try:
        result = build_bluray(project, disc_dir, reporter, fast=fast, keep_work=True, work=work,
                              cache=cache, image_dir=os.path.dirname(out_iso))
        reporter.step("iso", f"Writing {os.path.basename(out_iso)}")
        info = discimage.write_bluray(disc_dir, part, project.disc.label,
                                      udf_label=project.disc.name,
                                      on_progress=lambda f: reporter.progress("iso", f))
        os.replace(part, out_iso)
    except (Cancelled, KeyboardInterrupt):
        _remove_on_stop(build_dir)
        raise
    except BaseException as e:
        if not keep_work:
            _remove_on_failure(build_dir, e)
        raise
    finally:
        if os.path.exists(part):
            os.remove(part)
    result.update({"iso": out_iso, "iso_bytes": info["bytes"], "iso_tool": "builtin",
                   "iso_udf": info["udf_revision"]})
    result.pop("work_dir", None)
    if not keep_work:                   # (before the size check, which may fail)
        shutil.rmtree(build_dir, ignore_errors=True)
    capacity = bluray.CAPACITY[project.disc.bluray_target]
    if info["bytes"] > capacity:
        raise OncemoreError(f"the image is {info['bytes'] / 2**30:.2f} GiB, larger than "
                            f"{project.disc.bluray_target}", hint=_bd_hint(project),
                            code="image_too_big",
                            params={"gib": f"{info['bytes'] / 2**30:.2f}",
                                    "target": project.disc.bluray_target})
    if keep_work:
        result["build_dir"] = build_dir
    return result


def _bd_hint(project):
    return "Use BD50 or shorter titles." if project.disc.bluray_target != "BD50" \
        else "Use shorter titles."


def rom_bytes(project):
    """The size of disc.rom_files, which go on the disc beside the video."""
    total = 0
    for src in project.disc.rom_files:
        if os.path.isdir(src):
            total += sum(os.path.getsize(os.path.join(r, f))
                         for r, _, fs in os.walk(src) for f in fs)
        elif os.path.isfile(src):
            total += os.path.getsize(src)
    return total


def copy_rom_files(project, out_dir):
    """DVD-ROM content: copy disc.rom_files next to VIDEO_TS. Returns bytes."""
    total = 0
    for src in project.disc.rom_files:
        dst = os.path.join(out_dir, os.path.basename(src.rstrip(os.sep)))
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        elif os.path.exists(dst):
            os.remove(dst)
        if os.path.isdir(src):
            shutil.copytree(src, dst)
            total += sum(os.path.getsize(os.path.join(r, f))
                         for r, _, fs in os.walk(dst) for f in fs)
        else:
            shutil.copy2(src, dst)
            total += os.path.getsize(dst)
    return total


def _layer_break_want(project):
    """disc.layer_break as (titleset, title number, chapter), or None (auto)."""
    if not project.disc.layer_break:
        return None
    tid, ch = project.disc.layer_break
    t = project.title(tid)
    return t.titleset, t.number, ch


def _layer_break_shift(project, disc_dir, iso_tool):
    """Sectors the built-in writer moves VIDEO_TS by so the layer break
    chapter starts on an ECC block (0 for the other ISO tools, or when the
    disc fits on one layer or no chapter would do: layer_break says so)."""
    if tools.iso_tool(iso_tool)[0] != "builtin":
        return 0
    plan = discimage.plan_dvd(disc_dir)
    if not layerbreak.needed(plan["total"]):
        return 0
    found = layerbreak.chapters(layerbreak.read_folder(os.path.join(disc_dir, "VIDEO_TS")))
    chapters = [(v, t, c, plan["video_ts"] + s) for v, t, c, s in found]
    try:
        return layerbreak.pick(chapters, plan["total"], _layer_break_want(project),
                               shift_ok=True)[2]
    except OncemoreError:
        return 0


def layer_break(project, image, reporter, warnings):
    """The layer break of a dual-layer image: {"sector", "title", "chapter",
    "layer0_sectors", "layer1_sectors"}, or None when it fits on one layer.
    A chosen chapter that cannot be the break is an error; with "auto" and
    no chapter that works, a warning (the disc writer then picks the middle)."""
    chapters, total = layerbreak.iso_chapters(image)
    if not layerbreak.needed(total):
        return None
    want = _layer_break_want(project)
    try:
        c, sector, _ = layerbreak.pick(chapters, total, want)
    except OncemoreError as e:
        if want:
            raise OncemoreError(e.message, hint="Choose a chapter nearer the middle of the disc "
                                "(Disc > Layer break), or \"auto\". The built-in ISO writer "
                                "puts any chapter on an ECC block; other ISO tools may not.")
        msg = f"{e.message}; the disc writer will put the layer break in the middle of the disc"
        warnings.append(msg)
        reporter.warn(msg)
        return None
    title = next(t for t in project.titles if (t.titleset, t.number) == c[:2])
    return {"sector": sector, "title": title.id, "chapter": c[2],
            "layer0_sectors": sector, "layer1_sectors": total - sector}


def partial_image(out_iso):
    """Where an image is written before it takes the place of `out_iso`
    (hidden, beside it, still ending in .iso for the ISO tools that add the
    extension themselves): a stopped or failed build never leaves a cut-off
    image in place of a finished one (DECISIONS §188)."""
    d, name = os.path.split(out_iso)
    return os.path.join(d, f".{os.path.splitext(name)[0]}.part.iso")


def _build_iso(project, out_iso, reporter, fast=False, keep_work=False, iso_tool="auto",
              build_dir=None, cache=True):
    tools.require([], need_iso=True, iso_preference=iso_tool)
    out_iso = os.path.abspath(out_iso)
    own_dir = build_dir is None
    if own_dir:
        stem = os.path.splitext(os.path.basename(out_iso))[0]
        build_dir = os.path.join(os.path.dirname(out_iso), f".{stem}.oncemore-build")
    build_dir = os.path.abspath(build_dir)
    disc_dir = os.path.join(build_dir, "disc")
    work = os.path.join(build_dir, ".work")
    part = partial_image(out_iso)
    if own_dir:
        _remove_stale(build_dir, part)
    dual = project.disc.target == "DVD9"
    try:
        result = build(project, disc_dir, reporter, fast=fast, keep_work=True, work=work,
                       cache=cache, image_dir=os.path.dirname(out_iso))
        reporter.step("iso", f"Writing {os.path.basename(out_iso)}")
        shift = _layer_break_shift(project, disc_dir, iso_tool) if dual else 0
        info = iso.make_iso(disc_dir, part, project.disc.label, iso_tool,
                            log=os.path.join(work, "logs", "iso.log"), reporter=reporter,
                            shift=shift, udf_name=project.disc.name)
        if dual:
            lb = layer_break(project, part, reporter, info["warnings"])
        os.replace(part, out_iso)
    except (Cancelled, KeyboardInterrupt):
        _remove_on_stop(build_dir)
        raise
    except BaseException as e:
        if not keep_work:
            _remove_on_failure(build_dir, e)
        raise
    finally:
        if os.path.exists(part):
            os.remove(part)
    result.update({"iso": out_iso, "iso_bytes": info["bytes"], "iso_tool": info["tool"],
                   "iso_udf": info["udf"], "volume_names": info["volume_names"]})
    result["warnings"] = result["warnings"] + info["warnings"]
    if dual:
        result["layer_break"] = lb
    result.pop("work_dir", None)
    if not keep_work:                   # (before the size check, which may fail)
        shutil.rmtree(build_dir, ignore_errors=True)
    if info["bytes"] > project.disc.capacity:
        raise OncemoreError(f"ISO is {info['bytes'] / 2**30:.2f} GiB, larger than "
                            f"{project.disc.target}", code="image_too_big",
                            params={"gib": f"{info['bytes'] / 2**30:.2f}",
                                    "target": project.disc.target})
    if keep_work:
        result["build_dir"] = build_dir
    return result


def build_iso(project, out_iso, reporter, **kw):
    """A DVD image (VIDEO_TS, written as UDF 1.02 + ISO 9660): one build of
    the same image at a time (_ImageLock)."""
    writes.output(out_iso, "file", project, name=f"{output_name(project.disc)}.iso")
    with _ImageLock(os.path.abspath(out_iso)):
        return _build_iso(project, out_iso, reporter, **kw)


def build_bluray_iso(project, out_iso, reporter, **kw):
    """A Blu-ray disc image: one build of the same image at a time (_ImageLock)."""
    writes.output(out_iso, "file", project, name=f"{output_name(project.disc)}.iso")
    with _ImageLock(os.path.abspath(out_iso)):
        return _build_bluray_iso(project, out_iso, reporter, **kw)
