"""Reading a DVD-Video disc back as sources (DECISIONS §240).

A disc whose recordings are lost can be authored again: its titles become
title sources, each with its chapters. The disc is a VIDEO_TS folder (or a
folder holding one: a mounted disc) or an ISO image, read through its
ISO 9660 directory, so nothing has to be mounted.

Written from the public descriptions only: dvdinfo's ifo.html, ifo_vmg.html,
ifo_vts.html and pgc.html (dvdnav.mplayerhq.hu/dvdinfo) for the IFOs, and
ECMA-119 for the ISO 9660 directory. It reads what it needs and nothing
more:

* VIDEO_TS.IFO: "DVDVIDEO-VMG" at 0, the TT_SRPT (table of titles) at the
  sector 0xC4 points to; each 12-byte entry gives the title's angles,
  chapters (PTTs), title set (VTSN) and title number in it (VTS_TTN).
* VTS_nn_0.IFO: "DVDVIDEO-VTS" at 0, the video attributes at 0x200 (the
  standard, the aspect), the audio streams at 0x202/0x204, the
  VTS_PTT_SRPT (0xC8) giving each chapter's program chain and program, and
  the VTS_PGCI (0xCC) with the program chains: their program map (the
  entry cell of each program) and cell playback table (each cell's time,
  BCD with the frame rate in the top bits of the frame byte, and its first
  and last sectors, counted from the start of VTS_nn_1.VOB).

A title is copied out as the sectors of its cells, VTS_nn_1.VOB, _2, ...
read as one: a program stream ffmpeg reads (the navigation packs are a
private stream it passes over). Angle blocks: the first angle's cells only.
Subpictures (the disc's subtitles), menus and navigation are not taken.
"""

import contextlib
import json
import os
import re
import struct
import subprocess

from . import space
from .errors import OncemoreError

SECTOR = 2048


# -- where the disc's files are -----------------------------------------------------

class _Folder:
    def __init__(self, folder):
        self.where = folder
        self.names = {n.upper(): os.path.join(folder, n) for n in os.listdir(folder)}

    def size(self, name):
        return os.path.getsize(self.names[name])

    def read(self, name, offset=0, length=None):
        with open(self.names[name], "rb") as f:
            f.seek(offset)
            return f.read() if length is None else f.read(length)


def _bytes(n, most):
    return f"{n / 1e9:.2f} GB" if most >= 1e9 else f"{n / 1e6:.1f} MB"


def cut_off(path, need):
    """The error of an image whose file ends before the disc does: half copied, and its last title would only be
    shorter (§517)."""
    name, have = os.path.basename(path), os.path.getsize(path)
    have, need = _bytes(have, need), _bytes(need, need)
    return OncemoreError(f"{name} is incomplete: the file ends before the disc does ({have} of {need})",
                         hint="Copy or make the image again, then try again.", code="disc_cut_off",
                         params={"file": name, "have": have, "need": need})


class _Iso:
    """The VIDEO_TS directory of an ISO 9660 file system (ECMA-119): the
    primary volume descriptor at sector 16, its root directory record at
    byte 156, and directory records (extent at 2, size at 10, both
    little-endian in the both-endian fields, flags at 25, name at 33)."""

    def __init__(self, path):
        self.where, self.path = path, path
        root = None
        with open(path, "rb") as f:
            for n in range(16, 32):
                f.seek(n * SECTOR)
                d = f.read(SECTOR)
                if len(d) < SECTOR or d[1:6] != b"CD001" or d[0] == 255:
                    break
                if d[0] == 1:
                    root = d[156:156 + 34]
                    break
            if root is None:
                raise OncemoreError(
                    f"{os.path.basename(path)}: no ISO 9660 directory in the image",
                    hint="Open the image in the Finder (or hdiutil attach on a Mac) and choose "
                         "the VIDEO_TS folder of the disc it shows.", code="disc_no_iso9660")
            top = self._entries(f, *self._extent(root))
            sub = top.get("VIDEO_TS")
            if sub is None or not sub[2]:
                raise OncemoreError(f"{os.path.basename(path)}: no VIDEO_TS folder in the image",
                                    hint="Only a DVD-Video image can be read.",
                                    code="disc_no_video_ts")
            self.names = {k: v for k, v in self._entries(f, sub[0], sub[1]).items() if not v[2]}
        need = max((lba * SECTOR + size for lba, size, _ in self.names.values()), default=0)
        if need > os.path.getsize(path):
            raise cut_off(path, need)

    @staticmethod
    def _extent(rec):
        return struct.unpack("<I", rec[2:6])[0], struct.unpack("<I", rec[10:14])[0]

    def _entries(self, f, lba, size):
        out = {}
        f.seek(lba * SECTOR)
        data = f.read(size)
        o = 0
        while o < len(data):
            n = data[o]
            if n == 0:                      # (records do not cross sectors)
                o = (o // SECTOR + 1) * SECTOR
                continue
            rec = data[o:o + n]
            name = rec[33:33 + rec[32]]
            if name not in (b"\x00", b"\x01"):
                name = name.decode("ascii", "replace").split(";")[0].rstrip(".").upper()
                out[name] = (*self._extent(rec), bool(rec[25] & 2))
            o += n
        return out

    def size(self, name):
        return self.names[name][1]

    def read(self, name, offset=0, length=None):
        lba, size = self.names[name][:2]
        length = size - offset if length is None else min(length, size - offset)
        with open(self.path, "rb") as f:
            f.seek(lba * SECTOR + offset)
            return f.read(max(0, length))


def open_disc(path):
    """The disc's VIDEO_TS files: `path` is an .iso, a VIDEO_TS folder, or a
    folder holding one (a disc as the Finder shows it)."""
    path = os.path.abspath(os.path.expanduser(path))
    if os.path.isfile(path):
        return _Iso(path)
    if not os.path.isdir(path):
        raise OncemoreError(f"not found: {path}", code="disc_not_found",
                            params={"path": path})
    inner = next((os.path.join(path, n) for n in os.listdir(path) if n.upper() == "VIDEO_TS"
                  and os.path.isdir(os.path.join(path, n))), None)
    src = _Folder(inner or path)
    if "VIDEO_TS.IFO" not in src.names:
        raise OncemoreError(f"{path}: no VIDEO_TS.IFO (not a DVD-Video disc or folder)",
                            hint="Choose a VIDEO_TS folder, a disc's folder or a DVD .iso image.",
                            code="disc_no_video_ts")
    return src


# -- the IFOs ------------------------------------------------------------------------

def _u16(d, o):
    return struct.unpack(">H", d[o:o + 2])[0]


def _u32(d, o):
    return struct.unpack(">I", d[o:o + 4])[0]


def _bcd(b):
    return (b >> 4) * 10 + (b & 15)


def frames_of(t):
    """A playback time (4 bytes BCD hh mm ss ff; bits 7-6 of ff: 11 = 30 fps,
    01 = 25) as (frames, nominal rate)."""
    rate = {3: 30, 1: 25}.get(t[3] >> 6)
    if rate is None:
        return 0, 30
    return ((_bcd(t[0]) * 60 + _bcd(t[1])) * 60 + _bcd(t[2])) * rate + _bcd(t[3] & 0x3F), rate


def seconds_of(frames, rate):
    """Frames at the nominal rate as seconds of the recording: an NTSC disc
    counts 30 a second where the picture has 29.97 (as oncemore writes
    them: videots.clock; and as dvdauthor's IFOs give them, observed)."""
    return frames * 1001 / 30000 if rate == 30 else frames / rate


AUDIO_CODECS = {0: "ac3", 2: "mp2", 3: "mp2", 4: "lpcm", 6: "dts"}


def _ifo(src, name, read):
    """read(bytes) of an IFO; where that is damaged, of the copy every disc has of it (.BUP; §517)."""
    first = None
    for n in (name, name[:-3] + "BUP"):
        if n in src.names:
            try:
                return read(src.read(n), name)
            except (struct.error, IndexError, KeyError):
                first = first or OncemoreError(f"{name} is damaged", hint="Copy the disc again, then try again.",
                                               code="disc_bad_ifo")
            except OncemoreError as e:
                first = first or e
    raise first or OncemoreError(f"{name} is damaged", hint="Copy the disc again, then try again.", code="disc_bad_ifo")


def _vts(src, n):
    name = f"VTS_{n:02d}_0.IFO"
    if name not in src.names:
        raise OncemoreError(f"{name} is missing", code="disc_bad_ifo")
    return _ifo(src, name, _title_set)


def _title_set(d, name):
    if d[:12] != b"DVDVIDEO-VTS":
        raise OncemoreError(f"{name} is not a title set's IFO", code="disc_bad_ifo")
    v = d[0x200]
    info = {"standard": "PAL" if (v >> 4) & 3 == 1 else "NTSC",
            "aspect": "16:9" if (v >> 2) & 3 == 3 else "4:3", "audio": []}
    for k in range(min(8, _u16(d, 0x202))):
        a = d[0x204 + 8 * k:0x204 + 8 * k + 8]
        lang = a[2:4].decode("ascii", "replace") if (a[0] >> 2) & 3 == 1 else None
        info["audio"].append({"codec": AUDIO_CODECS.get(a[0] >> 5),
                              "channels": (a[1] & 7) + 1,
                              "lang": lang if lang and re.fullmatch("[a-z]{2}", lang) else None})
    # chapters: per title (VTS_TTN), its (PGCN, PGN)s
    ptt = _u32(d, 0xC8) * SECTOR
    count, end = _u16(d, ptt), _u32(d, ptt + 4)
    offs = [_u32(d, ptt + 8 + 4 * k) for k in range(count)] + [end + 1]
    info["ptt"] = [[(_u16(d, ptt + o), _u16(d, ptt + o + 2)) for o in range(a, b, 4)]
                   for a, b in zip(offs, offs[1:])]
    # program chains: the entry cell of each program, and each cell
    pgci = _u32(d, 0xCC) * SECTOR
    pgcs = []
    for k in range(_u16(d, pgci)):
        p = pgci + _u32(d, pgci + 8 + 8 * k + 4)
        programs, cells = d[p + 2], d[p + 3]
        pmap = _u16(d, p + 0xE6)
        play = _u16(d, p + 0xE8)
        entry = [d[p + pmap + j] for j in range(programs)]
        cl = []
        for j in range(cells):
            c = p + play + 24 * j
            frames, rate = frames_of(d[c + 4:c + 8])
            cl.append({"mode": d[c] >> 6, "angle": (d[c] >> 4) & 3 == 1,
                       "frames": frames, "rate": rate,
                       "first": _u32(d, c + 8), "last": _u32(d, c + 20)})
        pgcs.append({"entry": entry, "cells": cl})
    info["pgcs"] = pgcs
    return info


def _titles(vmg, name):
    """The entry of each title in the video manager's IFO."""
    if vmg[:12] != b"DVDVIDEO-VMG":
        raise OncemoreError(f"{name} is not a video manager's IFO", code="disc_bad_ifo")
    tt = _u32(vmg, 0xC4) * SECTOR
    out = [vmg[tt + 8 + 12 * k:tt + 20 + 12 * k] for k in range(_u16(vmg, tt))]
    [e[7] for e in out]             # (whole, or the IFO is cut: IndexError)
    return out


def read_disc(path):
    """The disc's titles as players number them: dicts with `number`, `vts`,
    `chapters` (seconds from the title's start), `duration`, `angles`,
    `standard`, `aspect`, `audio` (codec, channels, language per stream),
    `ranges` (the sectors of VTS_nn_1.VOB... that are the title) and
    `bytes`."""
    src = open_disc(path)
    sets, out = {}, []
    for k, e in enumerate(_ifo(src, "VIDEO_TS.IFO", _titles)):
        vtsn, ttn = e[6], e[7]
        if vtsn not in sets:
            sets[vtsn] = _vts(src, vtsn)
        vts = sets[vtsn]
        if not 1 <= ttn <= len(vts["ptt"]):
            raise OncemoreError(f"title {k + 1}: no chapters in VTS {vtsn}", code="disc_bad_ifo")
        # the title's cells, in the order its chapters' program chains come;
        # a chapter's time is where its program's entry cell starts
        cells, starts, chapters, seen = [], {}, [], []
        for pgcn, pgn in vts["ptt"][ttn - 1]:
            if not 1 <= pgcn <= len(vts["pgcs"]):
                continue
            pgc = vts["pgcs"][pgcn - 1]
            if pgcn not in seen:
                seen.append(pgcn)
                for j, c in enumerate(pgc["cells"]):
                    if c["angle"] and c["mode"] != 1:
                        continue                # (other angles of an angle block)
                    starts[(pgcn, j + 1)] = sum(x["frames"] for x in cells)
                    cells.append(c)
            if 1 <= pgn <= len(pgc["entry"]):
                at = starts.get((pgcn, pgc["entry"][pgn - 1]))
                if at is not None:
                    chapters.append(at)
        rate = cells[0]["rate"] if cells else 30
        ranges = []
        for c in cells:
            if ranges and c["first"] == ranges[-1][1] + 1:
                ranges[-1][1] = c["last"]
            else:
                ranges.append([c["first"], c["last"]])
        chapters = sorted(set(chapters)) or [0]
        out.append({"number": k + 1, "vts": vtsn, "angles": e[1],
                    "chapters": [round(seconds_of(f, rate), 3) for f in chapters],
                    "duration": round(seconds_of(sum(c["frames"] for c in cells), rate), 3),
                    "standard": vts["standard"], "aspect": vts["aspect"],
                    "audio": vts["audio"], "ranges": [tuple(r) for r in ranges],
                    "bytes": sum((b - a + 1) * SECTOR for a, b in ranges)})
    return out


def copy_title(path, title, dest, progress=None):
    """Write the title's sectors (VTS_nn_1.VOB, _2, ... as one) to `dest`."""
    src = open_disc(path)
    parts, n = [], 1
    while f"VTS_{title['vts']:02d}_{n}.VOB" in src.names:
        name = f"VTS_{title['vts']:02d}_{n}.VOB"
        parts.append((name, src.size(name) // SECTOR))
        n += 1
    total = sum(s for _, s in parts)
    done = 0
    tmp = dest + ".part"
    with open(tmp, "wb") as out:
        for first, last in title["ranges"]:
            if last >= total:
                raise OncemoreError(f"title {title['number']}: its cells go past the end of the "
                                    f"title set's VOBs (sector {last} of {total})",
                                    code="disc_bad_ifo")
            sector = first
            while sector <= last:
                base = 0
                for name, size in parts:            # (the file holding this sector)
                    if sector < base + size:
                        break
                    base += size
                n = min(last + 1, base + size) - sector
                k = 0
                while k < n:                        # (in pieces of 16 MiB)
                    step = min(n - k, 8192)
                    out.write(src.read(name, (sector - base + k) * SECTOR, step * SECTOR))
                    k += step
                    done += step
                    if progress:
                        progress(done * SECTOR, title["bytes"])
                sector += n
    os.replace(tmp, dest)
    return dest


# -- into a project ------------------------------------------------------------------

def disc_label(path):
    """A name for the disc: an image's ISO 9660 volume name (byte 40 of the
    primary volume descriptor), else the folder's name."""
    path = os.path.abspath(os.path.expanduser(path))
    if os.path.isfile(path):
        with open(path, "rb") as f:
            f.seek(16 * SECTOR)
            d = f.read(SECTOR)
        if d[1:6] == b"CD001":
            name = d[40:72].decode("ascii", "replace").strip()
            if name:
                return name
        return os.path.splitext(os.path.basename(path))[0]
    if os.path.basename(path).upper() == "VIDEO_TS":
        path = os.path.dirname(path)
    return os.path.basename(path) or "DISC"


def _stream_ids(path):
    """The audio streams of a copied title as ffprobe numbers them, by their
    MPEG ids (a DVD's audio stream k is 0x80 + k for AC-3, 0x88 + k for DTS,
    0xA0 + k for LPCM, 0x1C0 + k for MPEG audio as ffmpeg gives it)."""
    from . import tools
    p = subprocess.run([tools.find("ffprobe"), "-v", "error", "-select_streams", "a",
                        "-show_entries", "stream=id", "-of", "csv=p=0", path],
                       capture_output=True, text=True, timeout=120)
    return [line.strip().lower() for line in p.stdout.splitlines() if line.strip()]


AUDIO_IDS = {"ac3": 0x80, "dts": 0x88, "lpcm": 0xA0, "mp2": 0x1C0}


def _free_id(number, ids):
    tid, k = f"t{number}", 2
    while tid in ids:
        tid, k = f"disc_t{number}" + ("" if k == 2 else f"_{k}"), k + 1
    return tid


def _folder(path, made):
    """`path` made with what is missing above it, each folder made noted."""
    if not os.path.isdir(path):
        _folder(os.path.dirname(path), made)
        os.mkdir(path)
        made.append(path)


def take_back(made):
    """Remove what an import put on the disk (its files, and the folders that
    are empty then): the project does not name it."""
    for p in reversed(made):
        for remove, at in ((os.rmdir, p),) if os.path.isdir(p) else ((os.remove, p), (os.remove, p + ".part")):
            with contextlib.suppress(OSError):
                remove(at)


def added_to(now, data, report):
    """The titles import_titles added to `data` added to the project as it is
    `now`: somebody else changed it while they were copied (§517)."""
    now, added = json.loads(json.dumps([now, data["titles"][-len(report["titles"]):]]))
    now.setdefault("version", 1)
    disc, titles = now.setdefault("disc", {}), now.setdefault("titles", [])
    now.setdefault("menus", [])
    for key in ("standard", "aspect", "label", "target"):
        disc.setdefault(key, data["disc"][key])
    ids = {t.get("id") for t in titles}
    for t, note in zip(added, report["titles"]):
        t["id"] = note["id"] = _free_id(note["number"], ids)
        ids.add(t["id"])
    for a, b in zip(added, added[1:]):
        a["end_action"] = f"title:{b['id']}"
    titles.extend(added)
    if not disc.get("first_play"):
        disc["first_play"] = f"title:{added[0]['id']}"
    return now


def import_titles(disc_path, data, project_dir, numbers=None, write=True, progress=None, made=None):
    """The disc's titles (`numbers`, players' numbers; default all) added to
    the project `data` (a dict, changed and returned with a report): each
    title's sectors copied to media/<disc>/title-NN.vob, a title with its
    chapters made from it. The picture is used as it is (transcode false)
    when it can go on the project's disc as it is (encode.dvd_compliance,
    the same check a build makes), else it is encoded; AC-3 sound is
    copied (audio.passthrough), DTS is always, LPCM and MPEG audio are
    encoded. Without `write`, nothing is copied and the titles are only
    listed. An import that fails or is stopped takes back what it copied;
    `made`: the list it is noted in, for a caller that fails later."""
    made = [] if made is None else made
    try:
        return _import_titles(disc_path, data, project_dir, numbers, write, progress, made)
    except BaseException:
        take_back(made)
        raise


def _import_titles(disc_path, data, project_dir, numbers, write, progress, made):
    from . import encode
    from .project import CAPACITY, Disc, normalize_label

    found = read_disc(disc_path)
    if not found:
        raise OncemoreError("the disc has no titles", code="disc_no_titles")
    if numbers:
        bad = [n for n in numbers if not 1 <= n <= len(found)]
        if bad:
            raise OncemoreError(f"no title {bad[0]} on the disc (it has {len(found)})",
                                code="disc_no_title", params={"n": bad[0], "count": len(found)})
        found = [t for t in found if t["number"] in numbers]
    data = json.loads(json.dumps(data))
    disc = data.setdefault("disc", {})
    disc.setdefault("standard", found[0]["standard"])
    disc.setdefault("aspect", found[0]["aspect"])
    disc.setdefault("label", normalize_label(disc_label(disc_path)))
    disc.setdefault("target", "DVD5" if sum(t["bytes"] for t in found) < CAPACITY["DVD5"]
                    else "DVD9")
    data.setdefault("version", 1)
    titles = data.setdefault("titles", [])
    data.setdefault("menus", [])
    ids = {t.get("id") for t in titles}
    stem = re.sub(r"[^\w.\- ()぀-ヿ一-鿿]", "_", disc_label(disc_path)).strip(" ._") or "disc"
    folder = os.path.join(project_dir, "media", stem)
    report = {"disc": disc_label(disc_path), "titles": [], "folder": os.path.relpath(folder, project_dir)}
    added = []
    if write:
        space.check([(project_dir, sum(t["bytes"] for t in found), "the disc's titles")])
    for t in found:
        tid = _free_id(t["number"], ids)
        ids.add(tid)
        name = f"title-{t['number']:02d}.vob"
        n = 2
        while os.path.exists(os.path.join(folder, name)):
            name, n = f"title-{t['number']:02d}-{n}.vob", n + 1
        rel = os.path.relpath(os.path.join(folder, name), project_dir).replace(os.sep, "/")
        entry = {"id": tid, "name": f"Title {t['number']}", "source": rel,
                 "chapters": t["chapters"]}
        if t["aspect"] != disc["aspect"]:
            entry["aspect"] = t["aspect"]
        note = {"number": t["number"], "id": tid, "source": rel, "chapters": len(t["chapters"]),
                "duration": t["duration"], "bytes": t["bytes"], "audio": t["audio"],
                "angles": t["angles"]}
        first = (t["audio"] or [{}])[0].get("codec")
        if first == "ac3":
            entry["audio"] = {"codec": "ac3", "passthrough": True}
        elif first == "dts":
            entry["audio"] = {"codec": "dts"}
        elif first == "lpcm":
            entry["audio"] = {"codec": "lpcm"}
        if write:
            _folder(folder, made)
            made.append(os.path.join(project_dir, rel))
            copy_title(disc_path, t, os.path.join(project_dir, rel), progress)
            full = os.path.join(project_dir, rel)
            ffids = _stream_ids(full)
            if len(t["audio"]) > 1:
                tracks = []
                for j, a in enumerate(t["audio"]):
                    want = AUDIO_IDS.get(a["codec"])
                    want = None if want is None else hex(want + j)
                    tr = {"source": rel, "stream": ffids.index(want) if want in ffids else j}
                    if a.get("lang"):
                        tr["lang"] = a["lang"]
                    tracks.append(tr)
                entry["audio_tracks"] = tracks
            # the picture as it is, when a build would take it so
            info = dict(encode.probe(full), gop=encode.longest_gop(full))
            probe_disc = Disc(label=disc["label"], standard=disc["standard"],
                              aspect=entry.get("aspect", disc["aspect"]),
                              target=disc["target"], first_play="")
            why = encode.dvd_compliance(info, probe_disc)
            if why:
                note["encoded"] = why
            else:
                entry["transcode"] = False
        added.append(entry)
        report["titles"].append(note)
    for a, b in zip(added, added[1:]):
        a.setdefault("end_action", f"title:{b['id']}")
    titles.extend(added)
    if not disc.get("first_play"):
        disc["first_play"] = f"title:{added[0]['id']}"
    return data, report
