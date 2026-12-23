"""Step 7c of the Rust port (DECISIONS §415): the four disc libraries'
Rust crates (rust/vendor, path dependencies of oncemore-core) against the
Python copies oncemore vendors (oncemore/_vendor), on oncemore's own
inputs.

oncemore calls the libraries from code that is not ported yet (the VIDEO_TS
and BDMV writers, the subtitle muxer, the ISO writer, the menus' IG
streams, the Blu-ray subtitle tracks). The calls are recorded as oncemore
makes them, during real builds of the sample project and the test disc
(`python tests/rust_parity_libs.py record FOLDER ARGS...` runs `oncemore
ARGS...` with every such call written down: its arguments as JSON, the
files it reads copied aside, and what it made). Each call is then a parity
case: the Python driver replays it on the vendored Python library, the Rust
driver on the crate (rust/src/parity7c.rs), and what they make is compared
byte for byte; the Python replay is also compared with what the build
itself made, so a case is the call oncemore made.

Bytes in a spec are hex, or {"blob": sha256} for a file under FOLDER/blobs;
a path is relative to FOLDER ("in/<sha256>/<name>", copied when the call
was made); "{impl}" in an output path is "py" or "rs".
"""

import dataclasses
import datetime
import hashlib
import json
import os
import shutil
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from oncemore._vendor.bdmvkit import igs, m2ts, nav as bnav, pgs, program as bprog  # noqa: E402
from oncemore._vendor.bdmvkit.errors import BdmvError  # noqa: E402
from oncemore._vendor.dvdcc.errors import CaptionError  # noqa: E402
from oncemore._vendor.udfkit import bluray as ubluray, dvd as udvd, info as uinfo  # noqa: E402
from oncemore._vendor.udfkit.errors import UdfError  # noqa: E402
from oncemore._vendor.vtskit import lang, menu as vmenu, ps as vps, spu, subtitles as vsubs  # noqa: E402
from oncemore._vendor.vtskit import titleset as vts, vmg  # noqa: E402
from oncemore._vendor.vtskit.errors import VtsError  # noqa: E402

FIXED_DATE = datetime.datetime(2000, 1, 1, tzinfo=datetime.timezone.utc)
SMALL = 128          # bytes up to this many are hex in the spec, more a blob
MOST_INDEXED = 8     # pgs.indexed calls kept a build (each a whole frame)


# -- bytes and files ----------------------------------------------------------

def sha(b):
    return hashlib.sha256(b).hexdigest()


def digest(b):
    return [len(b), sha(bytes(b))]


def file_digest(path):
    h, n = hashlib.sha256(), 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            n += len(chunk)
    return [n, h.hexdigest()]


def tree_digests(folder):
    """{relative path: [size, sha256]} of every file under `folder`."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames.sort()
        for n in sorted(filenames):
            p = os.path.join(dirpath, n)
            out[os.path.relpath(p, folder).replace(os.sep, "/")] = file_digest(p)
    return out


class Store:
    """Where a recording keeps blobs and the files calls read."""

    def __init__(self, root):
        self.root = root
        self.lock = threading.Lock()

    def blob(self, b):
        b = bytes(b)
        if len(b) <= SMALL:
            return b.hex()
        h = sha(b)
        path = os.path.join(self.root, "blobs", h)
        with self.lock:
            if not os.path.exists(path):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as f:
                    f.write(b)
        return {"blob": h}

    def file(self, path):
        """A copy of the file as it is now: its path relative to the root."""
        h = file_digest(path)[1]
        rel = f"in/{h}/{os.path.basename(path)}"
        dst = os.path.join(self.root, *rel.split("/"))
        with self.lock:
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(path, dst)
        return rel

    def tree(self, folder):
        """A copy of the folder as it is now (files and empty folders)."""
        listing = []
        for dirpath, dirnames, filenames in os.walk(folder):
            dirnames.sort()
            rel = os.path.relpath(dirpath, folder).replace(os.sep, "/")
            listing.append(["d", rel])
            for n in sorted(filenames):
                listing.append(["f", f"{rel}/{n}", file_digest(os.path.join(dirpath, n))])
        rel = f"in/tree-{sha(json.dumps(listing).encode())}"
        dst = os.path.join(self.root, *rel.split("/"))
        with self.lock:
            if not os.path.exists(dst):
                shutil.copytree(folder, dst + ".part")
                os.rename(dst + ".part", dst)
        return rel


def unblob(root, v):
    if v is None:
        return None
    if isinstance(v, dict):
        with open(os.path.join(root, "blobs", v["blob"]), "rb") as f:
            return f.read()
    return bytes.fromhex(v)


def inpath(root, rel):
    return None if rel is None else os.path.join(root, *rel.split("/"))


# -- vtskit: specs of its objects, and back ---------------------------------------

def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else x


def enc_overlay(s, o):
    return None if o is None else {"width": o.width, "height": o.height, "pixels": s.blob(o.pixels)}


def dec_overlay(root, d):
    return None if d is None else spu.Overlay(d["width"], d["height"], unblob(root, d["pixels"]))


def enc_cue(s, c):
    return {"start": c.start, "end": c.end, "picture": enc_overlay(s, c.picture), "x": c.x, "y": c.y,
            "colours": list(c.colours), "contrasts": list(c.contrasts), "forced": bool(c.forced)}


def dec_cue(root, d):
    return vsubs.Cue(d["start"], d["end"], dec_overlay(root, d["picture"]), d["x"], d["y"],
                     tuple(d["colours"]), tuple(d["contrasts"]), forced=d["forced"])


def enc_button(s, b):
    return {"rect": list(b.rect), "command": s.blob(b.command), "up": b.up, "down": b.down, "left": b.left,
            "right": b.right, "auto": bool(b.auto)}


def dec_button(root, d):
    return vmenu.Button(tuple(d["rect"]), unblob(root, d["command"]), d["up"], d["down"], d["left"], d["right"],
                        auto=d["auto"])


def _val(v):
    """A tuple of a menu's colours or its still: as a list."""
    return list(v) if isinstance(v, (tuple, list)) else v


def enc_menu(s, m):
    return {"stream": s.file(m.stream) if m.stream else None, "buttons": [enc_button(s, b) for b in m.buttons],
            "overlay": enc_overlay(s, m.overlay), "highlight": _val(m.highlight), "select": _val(m.select),
            "normal": _val(m.normal), "cells": list(m.cells), "pre": [s.blob(c) for c in m.pre],
            "post": [s.blob(c) for c in m.post], "entry": m.entry, "first_button": m.first_button,
            "button_offset": m.button_offset, "uops": m.uops, "still": m.still, "up": m.up,
            "letterbox_buttons": m.letterbox_buttons}


def _tuple(v):
    return tuple(v) if isinstance(v, list) else v


def dec_menu(root, d):
    return vmenu.Menu(inpath(root, d["stream"]), [dec_button(root, b) for b in d["buttons"]],
                      dec_overlay(root, d["overlay"]), _tuple(d["highlight"]), _tuple(d["select"]),
                      _tuple(d["normal"]), tuple(d["cells"]), tuple(unblob(root, c) for c in d["pre"]),
                      tuple(unblob(root, c) for c in d["post"]), d["entry"], d["first_button"],
                      d["button_offset"], d["uops"], d["still"], d["up"], d["letterbox_buttons"])


def enc_title_buttons(s, tb):
    return {"start": tb.start, "end": tb.end, "buttons": [enc_button(s, b) for b in tb.buttons],
            "highlight": _val(tb.highlight), "select": _val(tb.select), "normal": _val(tb.normal),
            "overlay": enc_overlay(s, tb.overlay), "first_button": tb.first_button,
            "button_offset": tb.button_offset}


def dec_title_buttons(root, d):
    return vmenu.TitleButtons(d["start"], d["end"], [dec_button(root, b) for b in d["buttons"]],
                              _tuple(d["highlight"]), _tuple(d["select"]), _tuple(d["normal"]),
                              dec_overlay(root, d["overlay"]), d["first_button"], d["button_offset"])


def enc_part(s, p):
    if isinstance(p, vts.Angles):
        return {"angles": [s.file(x) for x in p.streams], "seamless": p.seamless, "ilvu_vobus": p.ilvu_vobus}
    return None if p is None else s.file(p)


def dec_part(root, d):
    if isinstance(d, dict):
        return vts.Angles(tuple(inpath(root, x) for x in d["angles"]), d["seamless"], d["ilvu_vobus"])
    return inpath(root, d)


def enc_title(s, t):
    return {"stream": s.file(t.stream) if t.stream else None, "chapters": list(t.chapters),
            "audio": [{"lang": a.lang, "channels": a.channels} for a in t.audio],
            "subpictures": [{"lang": x.lang, "content": x.content} for x in t.subpictures],
            "palette": [list(c) for c in t.palette], "pre": [s.blob(c) for c in t.pre],
            "post": [s.blob(c) for c in t.post],
            "cell_commands": [[k, s.blob(c)] for k, c in t.cell_commands.items()],
            "stills": [[k, v] for k, v in t.stills.items()], "uops": t.uops,
            "parts": [enc_part(s, p) for p in t.parts], "next_pgc": t.next_pgc, "prev_pgc": t.prev_pgc,
            "up_pgc": t.up_pgc, "buttons": [enc_title_buttons(s, b) for b in t.buttons]}


def dec_title(root, d):
    return vts.Title(inpath(root, d["stream"]), tuple(d["chapters"]),
                     tuple(vts.Audio(a["lang"], a["channels"]) for a in d["audio"]),
                     tuple(vts.Subpicture(x["lang"], x["content"]) for x in d["subpictures"]),
                     tuple(tuple(c) for c in d["palette"]), tuple(unblob(root, c) for c in d["pre"]),
                     tuple(unblob(root, c) for c in d["post"]),
                     {k: unblob(root, c) for k, c in d["cell_commands"]}, {k: v for k, v in d["stills"]},
                     d["uops"], tuple(dec_part(root, p) for p in d["parts"]), d["next_pgc"], d["prev_pgc"],
                     d["up_pgc"], tuple(dec_title_buttons(root, b) for b in d["buttons"]))


def titleset_summary(r):
    return [r.vts, r.ifo_sectors, r.vob_sectors, r.menu_sectors, r.menus, list(r.files)]


# -- bdmvkit -------------------------------------------------------------------------

def enc_ig_button(s, b):
    return {"id": b.id, "x": b.x, "y": b.y, "w": b.w, "h": b.h, "selected": s.blob(b.selected),
            "activated": None if b.activated is None else s.blob(b.activated),
            "normal": None if b.normal is None else s.blob(b.normal),
            "commands": [s.blob(c) for c in b.commands], "nav": [[k, v] for k, v in b.nav.items()],
            "auto": bool(b.auto)}


def dec_ig_button(root, d):
    return igs.Button(d["id"], d["x"], d["y"], d["w"], d["h"], unblob(root, d["selected"]),
                      unblob(root, d["activated"]), unblob(root, d["normal"]),
                      [unblob(root, c) for c in d["commands"]], dict(d["nav"]), d["auto"])


_BUTTON_FIELDS = ("id", "action", "audio", "subtitle", "transition", "override")


def enc_program(s, p):
    """A bdmvkit Program; `s` None leaves the clips' paths as they are (the
    navigation alone needs none)."""
    clip = (lambda x: None if x is None else s.file(x)) if s else (lambda x: x)
    buttons = (lambda bs: [{k: getattr(b, k, None) for k in _BUTTON_FIELDS} for b in bs])
    return {
        "titles": [{"id": t.id, "clip": clip(t.clip), "fps": list(t.fps), "chapters": list(t.chapters),
                    "audio": [[a.coding, a.channels, a.lang, bool(a.default), a.rate] for a in t.audio],
                    "subtitles": [[x.lang, bool(x.default), bool(x.forced)] for x in t.subtitles],
                    "end": t.end, "prohibit": list(t.prohibit), "popup": bool(t.popup),
                    "popup_buttons": buttons(t.popup_buttons), "hold": bool(t.hold),
                    "angles": [clip(a) for a in t.angles], "tail": clip(t.tail),
                    "tail_audio": None if t.tail_audio is None else [
                        [a.coding, a.channels, a.lang, a.default, a.rate] for a in t.tail_audio]} for t in p.titles],
        "playlists": [{"id": x.id, "items": [[i.title, i.first, i.last] for i in x.items], "order": x.order,
                       "end": x.end} for x in p.playlists],
        "menus": [{"id": m.id, "clip": clip(m.clip), "buttons": buttons(m.buttons),
                   "fps": None if m.fps is None else list(m.fps), "default": m.default, "still": bool(m.still),
                   "still_time": m.still_time, "loop_point": m.loop_point, "loop": m.loop, "end": m.end,
                   "music": bool(m.music), "prohibit": list(m.prohibit)} for m in p.menus],
        "first_play": p.first_play, "title_key": p.title_key, "fps": None if p.fps is None else list(p.fps),
        "video": p.video, "transitions": [[k, clip(v)] for k, v in p.transitions.items()]}


def dec_program(root, d, clips=None):
    """The Program of a spec; `clips` maps a spec's clip paths to where the
    replay copied them."""
    def clip(x):
        if x is None or root is None:
            return x
        return (clips or {}).get(x, inpath(root, x))

    def buttons(bs):
        return [bprog.Button(**b) for b in bs]
    titles = [bprog.Title(t["id"], clip(t["clip"]), tuple(t["fps"]), list(t["chapters"]),
                          [bprog.Audio(*a) for a in t["audio"]],
                          [bprog.Subtitle(*x) for x in t["subtitles"]], t["end"], list(t["prohibit"]), t["popup"],
                          buttons(t["popup_buttons"]), t["hold"], [clip(a) for a in t["angles"]], clip(t["tail"]),
                          None if t["tail_audio"] is None else [bprog.Audio(*a) for a in t["tail_audio"]])
              for t in d["titles"]]
    playlists = [bprog.Playlist(x["id"], [bprog.PlaylistItem(*i) for i in x["items"]], x["order"], x["end"])
                 for x in d["playlists"]]
    menus = [bprog.Menu(m["id"], clip(m["clip"]), buttons(m["buttons"]),
                        None if m["fps"] is None else tuple(m["fps"]), m["default"], m["still"], m["still_time"],
                        m["loop_point"], m["loop"], m["end"], m["music"], list(m["prohibit"]))
             for m in d["menus"]]
    return bprog.Program(titles, playlists, menus, d["first_play"], d["title_key"],
                         None if d["fps"] is None else tuple(d["fps"]), d["video"],
                         {k: clip(v) for k, v in d["transitions"]})


def program_clips(d):
    """Every clip path a Program spec names, in order, once each."""
    out = []
    for t in d["titles"]:
        out += [t["clip"]] + list(t["angles"]) + ([t["tail"]] if t["tail"] else [])
    out += [m["clip"] for m in d["menus"]] + [v for _, v in d["transitions"]]
    return list(dict.fromkeys(x for x in out if x))


# -- what a replay prints -------------------------------------------------------------

def raised(e):
    """A library's error as the drivers print it: OSError and its kinds as
    "OSError" (the crates name the error number, not the class)."""
    kind = "OSError" if isinstance(e, OSError) else type(e).__name__
    return {"raise": kind, "message": str(e)}


def caught(f):
    try:
        return {"ok": f()}
    except Exception as e:
        return raised(e)


def jsonable(v):
    return json.loads(json.dumps(v))


# -- the replays (the Python driver's side) ------------------------------------------

def _out(root, n, impl):
    out = os.path.join(root, impl, str(n))
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    return out


def replay_videots(root, n, spec, impl="py"):
    out = _out(root, n, impl)
    folder = os.path.join(out, "VIDEO_TS")
    os.makedirs(folder)
    done, results = [], []
    for t in spec["titlesets"]:
        r = caught(lambda t=t: vts.write(folder, t["vts"], [dec_title(root, x) for x in t["titles"]],
                                         [dec_menu(root, m) for m in t["menus"]], t["language"], t["pan_scan"],
                                         t["letterbox"], tuple(t["captions"])))
        if "ok" in r:
            results.append(r["ok"])
            r = {"ok": titleset_summary(r["ok"])}
        done.append(r)
        if "raise" in r:
            break
    v = spec["vmg"]
    vmg_out = None
    if v is not None and len(results) == len(spec["titlesets"]):
        vmg_out = caught(lambda: vmg.write(
            folder, results, [dec_menu(root, m) for m in v["menus"]],
            None if v["first_play"] is None else [unblob(root, c) for c in v["first_play"]], v["language"],
            v["provider"], v["pal"], v["pan_scan"], v["letterbox"]))
    return {"titlesets": done, "vmg": vmg_out, "files": tree_digests(folder)}


def replay_mux(root, n, spec, impl="py"):
    out = os.path.join(_out(root, n, impl), "out.mpg")
    streams = {k: [dec_cue(root, c) for c in cues] for k, cues in spec["streams"]}

    def run():
        with vps.Mapped(inpath(root, spec["stream"])) as data, open(out, "wb") as f:
            return vsubs.mux(data, streams, spec["lead"], out=f)
    r = caught(run)
    return {"result": r, "file": file_digest(out) if os.path.exists(out) else None}


def replay_unit(root, spec):
    return caught(lambda: digest(vsubs.unit(dec_cue(root, spec))))


def replay_scan(root, spec):
    def run():
        with vps.Mapped(inpath(root, spec)) as data:
            st = vps.scan(data)
        return [len(st.pictures), st.sectors]
    return caught(run)


def replay_lang(spec):
    d = lang.Disc({(a, b): g for a, b, g in spec["titles"]},
                  lang.Menus(spec["vmgm"][0], dict(spec["vmgm"][1])),
                  {ts: lang.Menus(c, dict(e)) for ts, c, e in spec["sets"]})
    return [run_lang_call(d, c) for c in spec["calls"]]


def run_lang_call(d, call):
    what, args = call[0], call[1:]

    def hexes(cs):
        return None if cs is None else [c.hex() for c in cs]
    if what == "compile":
        return caught(lambda: hexes(d.compile(*args)))
    if what == "menu":
        return caught(lambda: (lambda r: [hexes(r[0]), hexes(r[1])])(d.menu(*args)))
    if what == "vmgm_pads":
        return caught(lambda: [hexes(p) for p in d.vmgm_pads()])
    if what == "vts_pad":
        return caught(lambda: hexes(d.vts_pad(*args)))
    raise ValueError(what)


def _date(s):
    return None if s is None else datetime.datetime.fromisoformat(s)


def image_result(r, iso):
    """write_image's statistics, the image's own path as {image}."""
    return jsonable(json.loads(json.dumps(r).replace(json.dumps(os.path.abspath(iso))[1:-1], "{image}")))


def replay_udf(root, n, spec, impl="py"):
    from oncemore import discimage
    out = _out(root, n, impl)
    kind = spec["kind"]
    src = inpath(root, spec.get("src"))
    if kind == "plan":
        return {"result": caught(lambda: jsonable(discimage.plan_dvd(src)))}
    if kind == "names":
        return {"result": caught(lambda: discimage.volume_names(inpath(root, spec["image"])))}
    iso = os.path.join(out, "image.iso")
    progress = []
    kw = {"date": _date(spec["date"])}
    if spec["progress"]:
        kw["on_progress"] = progress.append
    if spec["udf_label"] is not None:
        kw["udf_label"] = spec["udf_label"]
    if kind == "dvd":
        kw.update(shift=spec["shift"], ecc=spec["ecc"])
        r = caught(lambda: image_result(discimage.write_dvd(src, iso, spec["label"], **kw), iso))
    else:
        r = caught(lambda: image_result(discimage.write_bluray(src, iso, spec["label"], **kw), iso))
    return {"result": r, "progress": [len(progress), progress[-1] if progress else None],
            "file": file_digest(iso) if os.path.exists(iso) else None}


def replay_ig(root, spec):
    return caught(lambda: digest(bytes(igs.ig_stream(
        [dec_ig_button(root, b) for b in spec["buttons"]], spec["frame_rate"], spec["default"], spec["popup"],
        spec["button_offset"], spec["follow_selection"], tuple(spec["size"])))))


def replay_patch(root, n, spec, impl="py"):
    out = os.path.join(_out(root, n, impl), os.path.basename(spec["path"]))
    shutil.copyfile(inpath(root, spec["path"]), out)
    r = caught(lambda: igs.patch_ig_stream_type(out, spec["pmt_pid"], spec["pid"]))
    return {"result": r, "file": file_digest(out)}


def pic_out(p):
    return None if p is None else [digest(p[0])] + list(p[1:5])


def replay_pgs(root, n, spec, impl="py"):
    what = spec["what"]
    if what == "timeline":
        return caught(lambda: [None if x is None else list(x) for x in pgs.timeline(
            [_Span(a, b) for a, b in spec["cues"]])])
    if what == "indexed":
        return caught(lambda: pic_out(pgs.indexed(unblob(root, spec["rgba"]), spec["W"], spec["H"])))
    if what == "palette":
        return caught(lambda: [list(e) for e in pgs.palette(spec["fill"], spec["outline"])])
    if what == "picture_palette":
        return caught(lambda: [list(e) for e in pgs.picture_palette([tuple(c) for c in spec["colours"]])])
    out = os.path.join(_out(root, n, impl), spec["name"])
    pictures = [(a, b, None if p is None else (unblob(root, p[0]), *p[1:5]), [tuple(e) for e in entries])
                for a, b, p, entries in spec["pictures"]]
    r = caught(lambda: os.path.basename(pgs.write_sup(out, pictures, tuple(spec["size"]), spec["forced"])))
    return {"result": r, "file": file_digest(out) if os.path.exists(out) else None}


class _Span:
    def __init__(self, start, end):
        self.start, self.end = start, end


def replay_m2ts(root, spec):
    def run():
        s = m2ts.scan_m2ts(inpath(root, spec["path"]), spec["video_pid"])
        return [s.packets, s.first_pts, s.end_pts, s.pcr_pid, [list(e) for e in s.entries]]
    return caught(run)


def replay_program(root, n, spec, impl="py"):
    out = _out(root, n, impl)
    clips_dir = os.path.join(out, "clips")
    clips = {}
    for k, rel in enumerate(program_clips(spec["program"])):
        dst = os.path.join(clips_dir, str(k), os.path.basename(rel))
        os.makedirs(os.path.dirname(dst))
        shutil.copyfile(inpath(root, rel), dst)
        clips[rel] = dst
    disc = os.path.join(out, "disc")
    r = caught(lambda: bnav.write_program(dec_program(root, spec["program"], clips), disc, spec["move"]))
    bdmv = os.path.join(disc, "BDMV")
    return {"result": r, "files": tree_digests(bdmv) if os.path.isdir(bdmv) else {},
            "left": sorted(os.path.relpath(p, out).replace(os.sep, "/")
                           for p in clips.values() if os.path.exists(p))}


def navigation(spec):
    """The navigation of a Program (no clips): its titles, numbers, the
    objects, first play, top menu and every button's commands."""
    def run():
        nav = bnav.Navigation(dec_program(None, spec))
        objects = [[c.hex() for c in o] for o in nav.objects(None)]
        buttons = [[b.id, caught(lambda b=b: [c.hex() for c in nav.button(b)])]
                   for b in nav.program.buttons()]
        return {"titles": [list(t) for t in nav.titles], "numbers": nav.numbers, "first_play": nav.first_play,
                "top_menu": nav.top_menu, "objects": objects, "buttons": buttons}
    return caught(run)


def replay_captions(root, n, spec, impl="py"):
    """oncemore.captions.load of a file, and inject_file of what it loaded
    into a copy of an MPEG-2 video stream (spec "m2v")."""
    from oncemore import captions as occ
    out = _out(root, n, impl)
    schedule = None
    try:
        schedule, notes = occ.load(inpath(root, spec["path"]), spec["offset"], spec["position"],
                                   spec["standard"])
        loaded = {"ok": [[[f, a, b] for f, (a, b) in sorted(schedule.frames.items())], list(notes)]}
    except Exception as e:
        loaded = raised(e)
    result = {"load": loaded}
    if spec.get("m2v") and schedule is not None:
        copy = os.path.join(out, os.path.basename(spec["m2v"]))
        shutil.copyfile(inpath(root, spec["m2v"]), copy)
        result["inject"] = {"result": caught(lambda: occ.inject_file(copy, schedule)), "file": file_digest(copy)}
    return result


def disc_case(p):
    """videots.disc_of (ported to Rust) as the lang.Disc that compiles what
    the project's actions are as commands: in the menus (vtsm 1), at a
    title's end in each titleset (vts n) and as a button over the first
    title; then the pads."""
    from oncemore import author, videots
    d = videots.disc_of(p)
    actions = list(dict.fromkeys(p.actions() + p.actions(scripts=False)))
    try:
        sets = p.titleset_count
    except Exception:
        sets = 1

    def compile_(text, domain, ts):
        try:
            t = text()
        except Exception as e:
            return [{"raise": type(e).__name__}, None]
        return [t, caught(lambda: [c.hex() for c in d.compile(t, domain, ts)])]
    rows = []
    for a in actions:
        row = [a, compile_(lambda: author._menu_domain_command(p, a), "vtsm", 1)]
        for ts in range(1, min(sets, 3) + 1):
            row.append(compile_(lambda: author._end_command(p, a, ts), "vts", ts))
        if p.titles:
            row.append(compile_(lambda: author.title_button_command(p, p.titles[0], a), "vts", p.titles[0].titleset))
        rows.append(row)
    pads = caught(lambda: [[c.hex() for c in x] for x in d.vmgm_pads()])
    vts_pads = [caught(lambda ts=ts: (lambda r: None if r is None else [c.hex() for c in r])(d.vts_pad(ts)))
                for ts in range(1, sets + 1)]
    return {"actions": rows, "vmgm_pads": pads, "vts_pads": vts_pads}


# -- step 9a (§428): oncemore's own writers on the crate ----------------------------

def _project_of(spec):
    """The project as the build had it when it called the writer: built
    from its file (rust_parity_cli's facts) with what the build set on its
    titles (their chapters and video mode) put back."""
    from tests import rust_parity_cli as cli
    p = cli._project(spec["data"], spec["facts"])
    if isinstance(p, dict):
        return p
    for t in p.titles:
        for k, v in spec["set"].get(t.id, {}).items():
            setattr(t, k, v)
    return p


def _files_of(root, v):
    if isinstance(v, list):
        return tuple(inpath(root, x) for x in v)
    return inpath(root, v)


def dec_geom(d):
    from oncemore.menu import ButtonGeom
    return ButtonGeom(d["id"], tuple(d["rect"]), [], d.get("action", ""), dict(d["nav"]), d["auto"])


def dec_layouts(root, d):
    from oncemore.png4 import Canvas
    out = {}
    for mid, (geoms, canvas) in d.items():
        c = Canvas(canvas["width"], canvas["height"])
        c.pixels = bytearray(unblob(root, canvas["pixels"]))
        out[mid] = ([dec_geom(g) for g in geoms], c)
    return out


def replay_oncemore_videots(root, n, spec, impl="py"):
    from oncemore import encode, videots
    out = _out(root, n, impl)
    p = _project_of(spec)
    if isinstance(p, dict):
        return {"project": p}
    probes = {k: v for k, v in spec["probes"]}
    saved = encode.probe
    encode.probe = lambda path, *a, **kw: probes[path]
    try:
        r = caught(lambda: videots.write(
            p, {k: _files_of(root, v) for k, v in spec["menu_files"].items()},
            {k: inpath(root, v) for k, v in spec["title_files"].items()}, out,
            {k: inpath(root, v) for k, v in spec["transition_files"].items()},
            dec_layouts(root, spec["layouts"]), {k: [tuple(c) for c in v] for k, v in spec["palettes"].items()},
            {k: [inpath(root, x) for x in v] for k, v in spec["angle_files"].items()}))
    finally:
        encode.probe = saved
    folder = os.path.join(out, "VIDEO_TS")
    return {"result": r, "files": tree_digests(folder) if os.path.isdir(folder) else None}


def replay_oncemore_buttons(root, n, spec, impl="py"):
    from oncemore import titlebuttons
    out = _out(root, n, impl)
    p = _project_of(spec)
    if isinstance(p, dict):
        return {"project": p}
    mpg = os.path.join(out, spec["name"])
    src = inpath(root, spec["mpg"])
    if os.path.exists(src):
        shutil.copyfile(src, mpg)
    else:
        mpg = src            # (the error names the file asked for, in no implementation's folder)
    t = next(t for t in p.titles if t.id == spec["title"])
    r = caught(lambda: os.path.basename(titlebuttons.mux(t, mpg, tuple(spec["fps"]), spec["length"], spec["width"],
                                                          spec["height"])))
    made = os.path.splitext(mpg)[0] + ".buttons.mpg"
    return {"result": r, "file": file_digest(made) if os.path.exists(made) else None}


FUNCTIONS = {
    "libs.vtskit.videots": lambda root, n, spec: replay_videots(root, n, spec),
    "libs.vtskit.mux": lambda root, n, spec: replay_mux(root, n, spec),
    "libs.vtskit.unit": lambda root, n, spec: replay_unit(root, spec),
    "libs.vtskit.scan": lambda root, n, spec: replay_scan(root, spec),
    "libs.vtskit.lang": lambda root, n, spec: replay_lang(spec),
    "libs.udfkit.image": lambda root, n, spec: replay_udf(root, n, spec),
    "libs.bdmvkit.ig": lambda root, n, spec: replay_ig(root, spec),
    "libs.bdmvkit.patch": lambda root, n, spec: replay_patch(root, n, spec),
    "libs.bdmvkit.pgs": lambda root, n, spec: replay_pgs(root, n, spec),
    "libs.bdmvkit.m2ts": lambda root, n, spec: replay_m2ts(root, spec),
    "libs.bdmvkit.program": lambda root, n, spec: replay_program(root, n, spec),
    "libs.bdmvkit.navigation": navigation,
    "libs.dvdcc.captions": lambda root, n, spec: replay_captions(root, n, spec),
    "libs.oncemore.videots": lambda root, n, spec: replay_oncemore_videots(root, n, spec),
    "libs.oncemore.buttons": lambda root, n, spec: replay_oncemore_buttons(root, n, spec),
}


# -- the cases ---------------------------------------------------------------------------

# the builds recorded: (how the project is made, disc format)
BUILDS = (("testdisc", "dvd"), ("testdisc", "bluray"), ("init", "dvd"), ("init", "bluray"))


def record_builds(tmp, ffmpeg_dir=None):
    """Each of BUILDS made and built (`oncemore iso --fast`) with its library
    calls recorded: [recording folder], each with cases.json and want.json
    (the project, the work folder and the image itself are removed)."""
    import subprocess
    env = dict(os.environ)
    if ffmpeg_dir:
        env["PATH"] = ffmpeg_dir + os.pathsep + env.get("PATH", "")
    roots = []
    for k, (make, fmt) in enumerate(BUILDS):
        project = os.path.join(tmp, f"project-{k}")
        args = [make, project] + (["--format", fmt] if make == "testdisc" else [])
        run = subprocess.run([sys.executable, "-m", "oncemore", *args], capture_output=True, text=True, cwd=ROOT,
                             env=env)
        if run.returncode:
            raise RuntimeError(f"oncemore {' '.join(args)}: {run.stdout[-2000:]}{run.stderr[-2000:]}")
        root, iso, work = (os.path.join(tmp, f"rec-{k}"), os.path.join(tmp, f"disc-{k}.iso"),
                           os.path.join(tmp, f"build-{k}"))
        run = subprocess.run([sys.executable, os.path.abspath(__file__), "record", root, "iso", project, "-o", iso,
                              "--fast", "--format", fmt, "--build-dir", work], capture_output=True, text=True,
                             cwd=ROOT, env=env)
        if run.returncode:
            raise RuntimeError(f"recording {make} {fmt}: {run.stdout[-2000:]}{run.stderr[-2000:]}")
        for x in (project, work):
            shutil.rmtree(x, ignore_errors=True)
        if os.path.exists(iso):
            os.remove(iso)
        roots.append(root)
    return roots


def recorded(root):
    """(cases, wants) of a recording, its folder in place of {root}."""
    with open(os.path.join(root, "cases.json"), encoding="utf-8") as f:
        cases = json.load(f)
    with open(os.path.join(root, "want.json"), encoding="utf-8") as f:
        wants = json.load(f)
    return [{"fn": c["fn"], "args": [root if a == "{root}" else a for a in c["args"]]} for c in cases], wants


def _first(cases, fn, test=lambda spec: True):
    return next((c["args"][2] for c in cases if c["fn"] == fn and test(c["args"][2])), None)


def _inputs(root, ext):
    """The files of a recording's in/ with that extension, relative to it."""
    out = []
    folder = os.path.join(root, "in")
    for h in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        sub = os.path.join(folder, h)
        if os.path.isdir(sub) and not h.startswith("tree-"):
            out += [f"in/{h}/{n}" for n in sorted(os.listdir(sub)) if n.lower().endswith(ext)]
    return out


def more_cases(root, cases, rng):
    """Cases made from a recording's own: the streams and clips it read
    scanned, and calls changed to be refused (a titleset 100, a cue that
    ends first, a label a disc cannot carry, a menu without buttons, a
    colour that is none, a playlist of a title that is not there ...)."""
    import copy
    out, n = [], [10000]

    def add(fn, spec):
        n[0] += 1
        out.append({"fn": fn, "args": [root, n[0], spec]})

    for rel in _inputs(root, ".mpg")[:6] + _inputs(root, ".vob")[:2]:
        add("libs.vtskit.scan", rel)
    for rel in _inputs(root, ".m2ts")[:6]:
        add("libs.bdmvkit.m2ts", {"path": rel, "video_pid": 0x1011})
        add("libs.bdmvkit.m2ts", {"path": rel, "video_pid": rng.choice([0x1100, 0x1200, 0])})
    add("libs.bdmvkit.m2ts", {"path": "in/missing.m2ts", "video_pid": 0x1011})
    add("libs.vtskit.scan", "in/missing.mpg")

    v = _first(cases, "libs.vtskit.videots")
    if v:
        for change in ("vts", "language", "no titles", "provider", "first_play"):
            w = copy.deepcopy(v)
            if change == "vts":
                w["titlesets"][0]["vts"] = 100
            elif change == "language":
                w["titlesets"][0]["language"] = "english"
            elif change == "no titles":
                w["titlesets"][-1]["titles"] = []
            elif change == "provider":
                w["vmg"]["provider"] = "p" * 40
            else:
                w["vmg"]["first_play"] = ["30"]
            add("libs.vtskit.videots", w)
    u = _first(cases, "libs.vtskit.unit")
    if u:
        for start, end in ((2.0, 1.0), (-1.0, 1.0), (1, 1), (0, 1e-6)):
            add("libs.vtskit.unit", dict(u, start=start, end=end))
        add("libs.vtskit.unit", dict(u, x=-4))
        add("libs.vtskit.unit", dict(u, colours=[0, 1, 2, 99]))
    m = _first(cases, "libs.vtskit.mux")
    if m:
        add("libs.vtskit.mux", dict(m, lead=rng.choice([0, 0.5, 2])))
        bad = _inputs(root, ".m2ts") or _inputs(root, ".png")
        if bad:
            add("libs.vtskit.mux", dict(m, stream=bad[0]))
    lg = _first(cases, "libs.vtskit.lang")
    if lg:
        w = copy.deepcopy(lg)
        w["calls"] = [["compile", t, d, ts] for t, d, ts in (
            ("jump nowhere", "vtsm", 1), ("", "fp", 0), ("g0 = 1", "bogus", 0), ("jump title 99", "vmgm", 0),
            ("g1 = g2 + 3; if (g1 == 4) jump title 1", "vts", 1), ("g16 = 1", "vtsm", 1), ("{", "vts", 1),
            ("jump menu root", "fp", 0), ("jump vmgm menu", "vts", 1), ("g0 = random(9)", "vtsm", 1))]
        w["calls"] += [["menu", ["jump title 1", "jump menu root", "g0 = 1"], "jump title 1", "vtsm", 1],
                       ["menu", ["nope"], "", "vtsm", 1], ["menu", [], "", "fp", 0],
                       ["vts_pad", 7], ["vts_pad", 1], ["vmgm_pads"]]
        add("libs.vtskit.lang", w)

    img = _first(cases, "libs.udfkit.image", lambda x: x["kind"] in ("dvd", "bluray"))
    if img:
        for change in ({"label": "bad label!"}, {"label": "X" * 40}, {"label": ""},
                       {"udf_label": "Ü" * 40}, {"udf_label": "Plain Name"},
                       {"date": "1960-01-01T00:00:00+00:00"}, {"date": "2024-06-30T23:59:59.500000+09:00"},
                       {"progress": not img["progress"]}, {"src": "in/missing"}):
            add("libs.udfkit.image", dict(img, **change))
        if img["kind"] == "dvd":
            add("libs.udfkit.image", dict(img, ecc=not img["ecc"], shift=16))
            add("libs.udfkit.image", {"kind": "plan", "src": "in/missing"})
        names = _inputs(root, ".png")[:1] + _inputs(root, ".m2ts")[:1]
        for rel in names + ["in/missing.iso"]:
            add("libs.udfkit.image", {"kind": "names", "image": rel})

    ig = _first(cases, "libs.bdmvkit.ig")
    if ig:
        for change in ({"buttons": []}, {"frame_rate": 99}, {"default": "nope"}, {"popup": not ig["popup"]},
                       {"button_offset": 3}, {"follow_selection": True}, {"size": [720, 480]}):
            add("libs.bdmvkit.ig", dict(ig, **change))
    for f, o in (("#zz0000", "#000000"), ("#ffffff", "black"), ("#ffffff80", "#00000000"), ("", "")):
        add("libs.bdmvkit.pgs", {"what": "palette", "fill": f, "outline": o})
    add("libs.bdmvkit.pgs", {"what": "picture_palette", "colours": []})
    add("libs.bdmvkit.pgs", {"what": "picture_palette",
                             "colours": [[rng.randrange(256) for _ in range(4)] for _ in range(300)]})
    add("libs.bdmvkit.pgs", {"what": "timeline", "cues": sorted(
        [sorted([round(rng.uniform(0, 30), 3), round(rng.uniform(0, 30), 3)]) for _ in range(20)])})
    add("libs.bdmvkit.pgs", {"what": "indexed", "rgba": "00000000" * 4, "W": 0, "H": 2})
    sup = _first(cases, "libs.bdmvkit.pgs", lambda x: x["what"] == "write_sup")
    if sup:
        add("libs.bdmvkit.pgs", dict(sup, size=[0, 1080]))
        add("libs.bdmvkit.pgs", dict(sup, forced=not sup["forced"]))
    prog = _first(cases, "libs.bdmvkit.program")
    if prog:
        add("libs.bdmvkit.program", dict(prog, move=False))
        w = copy.deepcopy(prog)
        w["program"]["playlists"].append({"id": "pl-x", "items": [["no-such-title", 1, None]], "order": "sequential",
                                          "end": None})
        add("libs.bdmvkit.program", w)
        w = copy.deepcopy(prog)
        w["program"]["titles"][0]["chapters"] = [0.0, 1e6]
        add("libs.bdmvkit.program", w)
    # step 9a (§428): oncemore's videots.write and titlebuttons.mux changed
    v = _first(cases, "libs.oncemore.videots")
    if v:
        tids, mids = list(v["title_files"]), list(v["layouts"])
        for change in ("no layout", "no title file", "missing stream", "no palettes", "chapters", "pulldown",
                       "angles", "py311", "broken project", "pal palettes", "no menus' buttons", "missing menu",
                       "no probes", "missing angle", "late chapters", "big palette"):
            w = copy.deepcopy(v)
            if change == "no layout" and mids:
                del w["layouts"][rng.choice(mids)]
            elif change == "no title file":
                del w["title_files"][rng.choice(tids)]
            elif change == "missing stream":
                w["title_files"][rng.choice(tids)] = "in/missing.mpg"
            elif change == "no palettes":
                w["palettes"] = {}
            elif change == "chapters":
                t = rng.choice(tids)
                w["set"].setdefault(t, {})["chapters"] = [0.0, 1.5, 3.0, 4.25]
            elif change == "pulldown":
                w["set"].setdefault(rng.choice(tids), {})["video_mode"] = "pulldown"
            elif change == "angles":
                t = rng.choice(tids)
                w["angle_files"][t] = [w["title_files"][t]] * rng.choice([1, 2])
            elif change == "py311":
                w["py311"] = not w["py311"]
            elif change == "broken project":
                w["data"] = dict(w["data"], titles=[])
            elif change == "pal palettes":
                for t in tids:
                    w["palettes"][t] = [[rng.randrange(16, 236), rng.randrange(16, 241), rng.randrange(16, 241)]
                                        for _ in range(rng.choice([1, 3, 4]))]
            elif change == "no menus' buttons":
                for mid in mids:
                    w["layouts"][mid][0] = []
            elif change == "missing menu" and w["menu_files"]:
                k = rng.choice(list(w["menu_files"]))
                w["menu_files"][k] = (["in/missing.mpg", "in/missing.mpg"] if isinstance(w["menu_files"][k], list)
                                      else "in/missing.mpg")
            elif change == "no probes":
                w["probes"] = []
            elif change == "missing angle":
                w["angle_files"][rng.choice(tids)] = ["in/missing.mpg"]
            elif change == "late chapters":
                w["set"].setdefault(rng.choice(tids), {})["chapters"] = [0.0, 5000.0]
            elif change == "big palette":
                w["palettes"][rng.choice(tids)] = [[16, 128, 128]] * 17
            add("libs.oncemore.videots", w)
    b = _first(cases, "libs.oncemore.buttons")
    if b:
        for change in ("length", "no length", "pal", "fps", "missing", "not a stream", "small", "big"):
            w = copy.deepcopy(b)
            if change == "length":
                w["length"] = rng.uniform(1.0, 60.0)
            elif change == "no length":
                w["length"] = None
            elif change == "pal":
                w["width"], w["height"] = 720, 576
            elif change == "fps":
                w["fps"] = rng.choice([[25, 1], [24000, 1001], [30000, 1001]])
            elif change == "missing":
                w["mpg"] = "in/missing.mpg"
            elif change == "not a stream":
                w["mpg"] = (_inputs(root, ".json") or _inputs(root, ".srt") or ["in/missing.mpg"])[0]
            elif change == "small":
                w["width"], w["height"] = 352, 240
            elif change == "big":
                w["width"], w["height"] = 1920, 1080
            add("libs.oncemore.buttons", w)

    return out


CAPTION_FILES = {
    "a.srt": "1\n00:00:01,000 --> 00:00:03,000\nHello, captions.\n\n2\n00:00:03,500 --> 00:00:05,000\n"
             "Second line\nwith two lines\n\n3\n00:00:05,100 --> 00:00:05,200\nToo quick\n",
    "b.vtt": "WEBVTT\n\n00:00:00.500 --> 00:00:02.000\n<i>Año</i> * ¿qué?\n\n00:00:02.000 --> 00:00:04.000 "
             "line:0\nAt the top\n",
    "c.ass": "[Script Info]\nScriptType: v4.00+\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, "
             "MarginR, MarginV, Effect, Text\nDialogue: 0,0:00:01.00,0:00:02.50,Default,,0,0,0,,{\\an8}Top\\NText\n"
             "Dialogue: 0,0:00:03.00,0:00:04.00,Default,,0,0,0,,Plain\n",
    "d.txt": "1 00:00:01:00 00:00:02:15 First\n2 00:00:03:00 00:00:04:00 Second\ncontinued\n",
    "e.scc": "Scenarist_SCC V1.0\n\n00:00:01:00\t9420 9420 94ae 94ae 94e0 94e0 4fcb 2080 942f 942f\n\n"
             "00:00:03:00\t942c 942c\n",
    "f.scc": "1\n00:00:01,000 --> 00:00:02,000\nnot scc\n",
    "g.srt": "",
    "h.srt": "1\n00:00:03,000 --> 00:00:01,000\nends first\n",
    "i.txt": "nothing here like a script\n",
    "j.vtt": "WEBVTT\n\n" + "".join(f"00:00:{k:02d}.000 --> 00:00:{k:02d}.900\n{'word ' * (k % 9 + 1)}\n\n"
                                   for k in range(30)),
}


def caption_cases(root, rng, ffmpeg=None):
    """oncemore.captions on subtitle and .scc files (good, broken, empty,
    missing), and inject_file into a short MPEG-2 stream ffmpeg makes."""
    import subprocess
    folder = os.path.join(root, "captions")
    os.makedirs(folder, exist_ok=True)
    for name, text in CAPTION_FILES.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(text)
    with open(os.path.join(folder, "k.srt"), "wb") as f:
        f.write(bytes(range(256)) * 4)
    m2v = None
    if ffmpeg:
        m2v = "captions/v.m2v"
        subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=720x480:rate=30000/1001",
                        "-t", "6", "-c:v", "mpeg2video", "-g", "15", "-bf", "2", "-f", "mpeg2video",
                        os.path.join(root, m2v)], check=True)
    out, n = [], 20000
    for name in sorted(CAPTION_FILES) + ["k.srt", "missing.srt", "missing.scc"]:
        for _ in range(3):
            n += 1
            spec = {"path": f"captions/{name}", "offset": rng.choice([0.0, 0.0, 1.5, -0.5, 0.25]),
                    "position": rng.choice(["bottom", "top", "middle"]), "standard": rng.choice(["NTSC", "PAL"])}
            if m2v:
                spec["m2v"] = m2v
            out.append({"fn": "libs.dvdcc.captions", "args": [root, n, spec]})
    return out


def navigation_cases(projects):
    """bdmvkit's Navigation of each project as oncemore makes it a Program
    (bluray.program, without clips)."""
    from oncemore import bluray
    from tests import rust_parity_cli as cli
    out = []
    for data, facts in projects:
        p = cli._project(data, facts)
        if isinstance(p, dict):
            continue
        try:
            prog = bluray.program(p)
        except Exception:
            continue
        out.append({"fn": "libs.bdmvkit.navigation", "args": [enc_program(None, prog)]})
    return out


# -- recording a build ---------------------------------------------------------------

class Recorder:
    """Every library call oncemore makes, as a parity case and what the
    call made (`want`, what the Python replay must give again)."""

    def __init__(self, root):
        self.root = root
        self.store = Store(root)
        self.cases, self.wants = [], []
        self.lock = threading.Lock()
        self.discs = []            # [lang spec] of each lang.Disc made
        self.sets = {}             # id(titleset result) -> its spec
        self.indexed = 0

    def add(self, fn, spec, want):
        with self.lock:
            n = len(self.cases)
            self.cases.append({"fn": fn, "args": ["{root}", n, spec]})
            self.wants.append(want)

    def save(self):
        for d in self.discs:
            self.add("libs.vtskit.lang", d, d.pop("want"))
        with open(os.path.join(self.root, "cases.json"), "w", encoding="utf-8") as f:
            json.dump(self.cases, f)
        with open(os.path.join(self.root, "want.json"), "w", encoding="utf-8") as f:
            json.dump(self.wants, f)

    # each wrapper calls the library as oncemore asked and keeps the call

    def install(self):
        from oncemore import bdmenu, bluray, build
        rec, s = self, self.store
        self.install_9a()

        orig_ts = vts.write

        def ts_write(folder, vts_, titles, menus=(), language="en", pan_scan=True, letterbox=True,
                     captions=(False, False)):
            spec = {"vts": vts_, "titles": [enc_title(s, t) for t in titles],
                    "menus": [enc_menu(s, m) for m in menus], "language": language, "pan_scan": pan_scan,
                    "letterbox": letterbox, "captions": list(captions)}
            r = orig_ts(folder, vts_, titles, menus, language, pan_scan, letterbox, captions)
            rec.sets[id(r)] = (spec, r)
            return r
        vts.write = ts_write

        orig_vmg = vmg.write

        def vmg_write(folder, titlesets, menus=(), first_play=None, language="en", provider="vtskit", pal=None,
                      pan_scan=True, letterbox=True):
            spec = {"titlesets": [rec.sets[id(t)][0] for t in titlesets],
                    "vmg": {"menus": [enc_menu(s, m) for m in menus],
                            "first_play": None if first_play is None else [s.blob(c) for c in first_play],
                            "language": language, "provider": provider, "pal": pal, "pan_scan": pan_scan,
                            "letterbox": letterbox}}
            r = orig_vmg(folder, titlesets, menus, first_play, language, provider, pal, pan_scan, letterbox)
            rec.add("libs.vtskit.videots", spec, {
                "titlesets": [{"ok": titleset_summary(t)} for t in titlesets], "vmg": {"ok": r},
                "files": tree_digests(folder)})
            return r
        vmg.write = vmg_write

        orig_mux = vsubs.mux

        def mux(data, streams, lead=vsubs.LEAD, out=None):
            spec = {"stream": s.file(data.file.name), "lead": lead,
                    "streams": [[k, [enc_cue(s, c) for c in cues]] for k, cues in streams.items()]}
            r = orig_mux(data, streams, lead, out)
            out.flush()
            rec.add("libs.vtskit.mux", spec, {"result": {"ok": r}, "file": file_digest(out.name)})
            return r
        vsubs.mux = mux

        orig_unit = vsubs.unit

        def unit(cue):
            spec = enc_cue(s, cue)
            try:
                r = orig_unit(cue)
            except Exception as e:
                rec.add("libs.vtskit.unit", spec, raised(e))
                raise
            rec.add("libs.vtskit.unit", spec, {"ok": digest(r)})
            return r
        vsubs.unit = unit

        orig_count = build.picture_count

        def picture_count(mpg):
            r = orig_count(mpg)
            with vps.Mapped(mpg) as data:
                sectors = vps.scan(data).sectors
            rec.add("libs.vtskit.scan", s.file(mpg), {"ok": [r, sectors]})
            return r
        build.picture_count = picture_count

        orig_disc = lang.Disc

        class Disc(orig_disc):
            def __init__(self, titles, vmgm=None, titlesets=None):
                super().__init__(titles, vmgm, titlesets)
                self._rec = {"titles": [[a, b, g] for (a, b), g in self.titles.items()],
                             "vmgm": [self.vmgm.count, list(map(list, self.vmgm.entries.items()))],
                             "sets": [[k, m.count, list(map(list, m.entries.items()))]
                                      for k, m in self.titlesets.items()],
                             "calls": [], "want": []}
                rec.discs.append(self._rec)

            def _keep(self, call, f, show):
                try:
                    r = f()
                except Exception as e:
                    self._rec["calls"].append(call)
                    self._rec["want"].append(raised(e))
                    raise
                self._rec["calls"].append(call)
                self._rec["want"].append({"ok": show(r)})
                return r

            def compile(self, text, domain, vts=0):
                return self._keep(["compile", text, domain, vts], lambda: super(Disc, self).compile(text, domain, vts),
                                  lambda r: [c.hex() for c in r])

            def menu(self, buttons, post, domain="vtsm", vts=0):
                return self._keep(["menu", list(buttons), post, domain, vts],
                                  lambda: super(Disc, self).menu(buttons, post, domain, vts),
                                  lambda r: [[c.hex() for c in r[0]], [c.hex() for c in r[1]]])

            def vmgm_pads(self):
                return self._keep(["vmgm_pads"], lambda: super(Disc, self).vmgm_pads(),
                                  lambda r: [[c.hex() for c in p] for p in r])

            def vts_pad(self, vts):
                return self._keep(["vts_pad", vts], lambda: super(Disc, self).vts_pad(vts),
                                  lambda r: None if r is None else [c.hex() for c in r])
        lang.Disc = Disc

        # udfkit (through oncemore.discimage); the date fixed as tools/golden.py does
        def image(kind, orig):
            def write(src_dir, out_path, label, **kw):
                kw.setdefault("date", FIXED_DATE)
                given = kw.get("on_progress")
                progress = []

                def on_progress(x):
                    progress.append(x)
                    if given:
                        given(x)
                spec = {"kind": kind, "src": s.tree(src_dir), "label": label, "date": kw["date"].isoformat(),
                        "progress": given is not None, "udf_label": kw.get("udf_label")}
                if kind == "dvd":
                    spec.update(shift=kw.get("shift", 0), ecc=kw.get("ecc", False))
                if given is not None:
                    kw["on_progress"] = on_progress
                r = orig(src_dir, out_path, label, **kw)
                rec.add("libs.udfkit.image", spec, {
                    "result": {"ok": image_result(r, out_path)},
                    "progress": [len(progress), progress[-1] if progress else None],
                    "file": file_digest(out_path)})
                return r
            return write
        udvd.write_image = image("dvd", udvd.write_image)
        ubluray.write_image = image("bluray", ubluray.write_image)

        orig_plan = udvd.plan_image

        def plan_image(src_dir, ecc=False):
            r = orig_plan(src_dir, ecc)
            if ecc:                   # (as discimage.plan_dvd asks)
                rec.add("libs.udfkit.image", {"kind": "plan", "src": s.tree(src_dir)}, {"result": {"ok": r}})
            return r
        udvd.plan_image = plan_image

        orig_names = uinfo.volume_names

        def volume_names(path):
            r = orig_names(path)
            rec.add("libs.udfkit.image", {"kind": "names", "image": s.file(path)}, {"result": {"ok": r}})
            return r
        uinfo.volume_names = volume_names

        # bdmvkit
        orig_ig = igs.ig_stream

        def ig_stream(buttons, frame_rate, default=None, popup=False, button_offset=0, follow_selection=False,
                      size=(1920, 1080)):
            spec = {"buttons": [enc_ig_button(s, b) for b in buttons], "frame_rate": frame_rate,
                    "default": default, "popup": popup, "button_offset": button_offset,
                    "follow_selection": follow_selection, "size": list(size)}
            r = orig_ig(buttons, frame_rate, default, popup, button_offset, follow_selection, size)
            rec.add("libs.bdmvkit.ig", spec, {"ok": digest(bytes(r))})
            return r
        igs.ig_stream = ig_stream

        orig_patch = igs.patch_ig_stream_type

        def patch(path, pmt_pid=igs.PMT_PID, pid=igs.IG_PID):
            spec = {"path": s.file(path), "pmt_pid": pmt_pid, "pid": pid}
            r = orig_patch(path, pmt_pid, pid)
            rec.add("libs.bdmvkit.patch", spec, {"result": {"ok": r}, "file": file_digest(path)})
            return r
        bdmenu.patch_ig_stream_type = patch

        def pgs_call(what, orig, spec_of, show):
            def call(*a):
                spec = dict(spec_of(*a), what=what)
                try:
                    r = orig(*a)
                except Exception as e:
                    rec.add("libs.bdmvkit.pgs", spec, raised(e))
                    raise
                rec.add("libs.bdmvkit.pgs", spec, {"ok": show(r)})
                return r
            return call
        pgs.timeline = pgs_call("timeline", pgs.timeline, lambda cues: {"cues": [[c.start, c.end] for c in cues]},
                                lambda r: [None if x is None else list(x) for x in r])
        pgs.palette = pgs_call("palette", pgs.palette, lambda f, o: {"fill": f, "outline": o},
                               lambda r: [list(e) for e in r])
        pgs.picture_palette = pgs_call("picture_palette", pgs.picture_palette,
                                       lambda c: {"colours": [list(x) for x in c]}, lambda r: [list(e) for e in r])
        orig_indexed = pgs.indexed

        def indexed(rgba, W, H):
            with rec.lock:
                rec.indexed += 1
                keep = rec.indexed <= MOST_INDEXED
            if not keep:
                return orig_indexed(rgba, W, H)
            return pgs_call("indexed", orig_indexed, lambda r, w, h: {"rgba": s.blob(r), "W": w, "H": h},
                            pic_out)(rgba, W, H)
        pgs.indexed = indexed

        orig_sup = pgs.write_sup

        def write_sup(path, pictures, size, forced=False):
            spec = {"what": "write_sup", "name": os.path.basename(path), "size": list(size), "forced": forced,
                    "pictures": [[a, b, None if p is None else [s.blob(p[0]), *p[1:5]], [list(e) for e in entries]]
                                 for a, b, p, entries in pictures]}
            r = orig_sup(path, pictures, size, forced)
            rec.add("libs.bdmvkit.pgs", spec, {"result": {"ok": os.path.basename(r)}, "file": file_digest(path)})
            return r
        pgs.write_sup = write_sup

        orig_scan = bluray.scan_m2ts

        def scan_m2ts(path, video_pid=bluray.VIDEO_PID):
            r = orig_scan(path, video_pid)
            rec.add("libs.bdmvkit.m2ts", {"path": s.file(path), "video_pid": video_pid},
                    {"ok": [r.packets, r.first_pts, r.end_pts, r.pcr_pid, [list(e) for e in r.entries]]})
            return r
        bluray.scan_m2ts = scan_m2ts

        orig_write = bnav.write_program

        def write_program(program, out_dir, move=True):
            spec = {"program": enc_program(s, program), "move": move}
            r = orig_write(program, out_dir, move)
            rec.add("libs.bdmvkit.program", spec, {
                "result": {"ok": r}, "files": tree_digests(os.path.join(out_dir, "BDMV")),
                "left": [] if move else None})
            return r
        bnav.write_program = write_program


def _install_9a(self):
    """Step 9a (§428): oncemore's own videots.write and titlebuttons.mux,
    with the project as the build had it (its file, and what the build set
    on its titles) and the files they read."""
    import copy
    import sys as _sys
    from oncemore import encode, project as oproject, titlebuttons, videots
    rec, s = self, self.store
    loaded = {}
    orig_build = oproject.build_project

    def build_project(data, path, *a, **kw):
        loaded["data"], loaded["path"] = copy.deepcopy(data), path
        return orig_build(data, path, *a, **kw)
    oproject.build_project = build_project

    def base(project):
        return {"data": loaded["data"], "facts": {"path": loaded["path"], "home": os.path.expanduser("~"),
                                                   "check_files": False},
                "set": {t.id: {"chapters": list(t.chapters), "video_mode": getattr(t, "video_mode", None)}
                        for t in project.titles}}

    def files(v):
        return [s.file(x) for x in v] if isinstance(v, (tuple, list)) else s.file(v)

    orig_write = videots.write

    def write(project, menu_files, title_files, dest, transition_files=None, layouts=None, palettes=None,
              angle_files=None):
        probes = {}
        orig_probe = encode.probe

        def probe(path, *a, **kw):
            r = orig_probe(path, *a, **kw)
            probes[path] = jsonable(r)
            return r
        encode.probe = probe
        exc = None
        try:
            r = {"ok": orig_write(project, menu_files, title_files, dest, transition_files, layouts, palettes,
                                  angle_files)}
        except Exception as e:
            r, exc = raised(e), e
        finally:
            encode.probe = orig_probe
        spec = dict(base(project),
                    menu_files={k: files(v) for k, v in menu_files.items()},
                    title_files={k: s.file(v) for k, v in title_files.items()},
                    transition_files={k: s.file(v) for k, v in (transition_files or {}).items()},
                    layouts={k: [[{"id": g.id, "rect": list(g.rect), "nav": g.nav, "auto": g.auto,
                                   "action": g.action} for g in geoms],
                                 {"width": c.width, "height": c.height, "pixels": s.blob(bytes(c.pixels))}]
                             for k, (geoms, c) in (layouts or {}).items()},
                    palettes={k: [list(c) for c in v] for k, v in (palettes or {}).items()},
                    angle_files={k: [s.file(x) for x in v] for k, v in (angle_files or {}).items()},
                    probes=[[k, v] for k, v in probes.items()], py311=_sys.version_info < (3, 12))
        folder = os.path.join(dest, "VIDEO_TS")
        rec.add("libs.oncemore.videots", spec, {"result": jsonable(r),
                                                "files": tree_digests(folder) if os.path.isdir(folder) else None})
        if exc is not None:
            raise exc
        return r["ok"]
    videots.write = write

    rec_project = []
    orig_mux = titlebuttons.mux

    def mux(title, mpg, fps, length, width, height):
        spec = dict(base(rec_project[0]), title=title.id, mpg=s.file(mpg),
                    name=os.path.basename(mpg), fps=list(fps), length=length, width=width, height=height)
        r = orig_mux(title, mpg, fps, length, width, height)
        rec.add("libs.oncemore.buttons", spec, {"result": {"ok": os.path.basename(r)}, "file": file_digest(r)})
        return r
    titlebuttons.mux = mux

    from oncemore import build as obuild
    orig_build_ = obuild.build

    def build_(project, *a, **kw):
        rec_project[:] = [project]
        return orig_build_(project, *a, **kw)
    obuild.build = build_

Recorder.install_9a = _install_9a


def record(root, argv):
    """Run `oncemore ARGV` with every library call recorded into `root`
    (cases.json and want.json)."""
    from oncemore import cli
    os.makedirs(root, exist_ok=True)
    rec = Recorder(root)
    rec.install()
    try:
        code = cli.main(argv)
    finally:
        rec.save()
    return code


if __name__ == "__main__":
    if sys.argv[1:2] == ["record"]:
        sys.exit(record(os.path.abspath(sys.argv[2]), sys.argv[3:]))
    print(__doc__, file=sys.stderr)
    sys.exit(2)
