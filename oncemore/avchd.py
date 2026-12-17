"""AVCHD output for an SD card or a USB stick (DECISIONS §243).

AVCHD is the camcorders' format: H.264 and AC-3 or LPCM sound in an MPEG
transport stream, laid out as a Blu-ray's BDMV folder (the format is
derived from it, Wikipedia "AVCHD"). On a memory card the folder is
PRIVATE/AVCHD/BDMV and its files take 8.3 names, as FAT needs them:

  BDMV/index.bdmv         -> INDEX.BDM
  BDMV/MovieObject.bdmv   -> MOVIEOBJ.BDM
  BDMV/PLAYLIST/nnnnn.mpls -> nnnnn.MPL
  BDMV/CLIPINF/nnnnn.clpi -> nnnnn.CPI
  BDMV/STREAM/nnnnn.m2ts  -> nnnnn.MTS

and BACKUP holds the same copies under the same names. The folders a
Blu-ray has and AVCHD omits (JAR, AUXDATA; "many players prohibit" them)
are not written, nor BDJO, META or CERTIFICATE, which hold nothing here.
The files' contents are a Blu-ray's: index, movie objects, playlists and
clip information name each other by number, not by file name.

Limits that are checked (Wikipedia's specification table): a system data
rate of at most 24 Mbit/s on memory media (28 is for 1080p50/60, which
oncemore does not write), so the picture is capped at SYSTEM_BPS less the
sound and a margin for the transport stream; sound AC-3 or LPCM only (no
DTS); and FAT32 (SDHC cards) holds files under 4 GiB, so a larger clip is a
warning to use an SDXC card (exFAT).

Not checked, for want of a player: whether a given television or player
shows the menus (AVCHD has "menu navigation", but which features a player
offers is not described), and pop-up menus.
"""

import os
import shutil

SYSTEM_BPS = 24_000_000            # memory card media (Wikipedia, "System data rate")
MARGIN = 0.9                       # transport stream headers and the mux's slack
FAT32_MAX = 4 * 2**30 - 1          # the largest file FAT32 holds
ROOT = os.path.join("PRIVATE", "AVCHD", "BDMV")

_TOP = {"index.bdmv": "INDEX.BDM", "MovieObject.bdmv": "MOVIEOBJ.BDM"}
_EXT = {".mpls": ".MPL", ".clpi": ".CPI", ".m2ts": ".MTS"}
_FOLDERS = ("PLAYLIST", "CLIPINF", "STREAM")


def video_cap(project):
    """The highest video rate a title may peak at: SYSTEM_BPS with the
    margin, less the loudest title's sound."""
    audio = max((t.audio_bps for t in project.titles), default=0)
    return int(SYSTEM_BPS * MARGIN - audio)


def issues(project, copied):
    """What an AVCHD output refuses: DTS sound, and a picture used as it is
    whose own rate is above the cap (`copied`: {title id: its video bps})."""
    from .bluray import MIN_VIDEO_BPS
    out = []
    cap = video_cap(project)
    for i, t in enumerate(project.titles):
        where = f"titles[{i}]"
        if t.audio_codec == "dts":
            out.append({"path": f"{where}.audio.codec",
                        "message": "AVCHD sound is AC-3 or LPCM, not DTS"})
        if t.id in copied and copied[t.id] > cap:
            out.append({"path": f"{where}.transcode",
                        "message": f"the picture is used as it is at {copied[t.id] / 1e6:.1f} "
                                   f"Mbit/s; AVCHD allows {cap / 1e6:.1f} with this sound"})
    if cap < MIN_VIDEO_BPS:
        out.append({"path": "titles", "message": f"the sound leaves {max(0, cap) / 1e6:.1f} "
                                                 "Mbit/s for the picture (AVCHD's 24 Mbit/s in all)"})
    return out


def name_of(name):
    """A BDMV file's AVCHD (8.3) name."""
    if name in _TOP:
        return _TOP[name]
    base, ext = os.path.splitext(name)
    return base.upper() + _EXT[ext.lower()]


def lay_out(bdmv, out_dir):
    """Move a written BDMV folder's files to out_dir/PRIVATE/AVCHD/BDMV with
    their AVCHD names. Returns (the BDMV folder, its bytes, the clips of
    4 GiB or more)."""
    dest = os.path.join(out_dir, ROOT)
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    big, total = [], 0
    for sub in ("", "BACKUP"):
        os.makedirs(os.path.join(dest, sub), exist_ok=True)
        for name in _TOP:
            src = os.path.join(bdmv, sub, name)
            if os.path.isfile(src):
                os.replace(src, os.path.join(dest, sub, name_of(name)))
        for folder in _FOLDERS:
            src_dir = os.path.join(bdmv, sub, folder)
            if not os.path.isdir(src_dir):
                continue
            os.makedirs(os.path.join(dest, sub, folder), exist_ok=True)
            for name in sorted(os.listdir(src_dir)):
                if os.path.splitext(name)[1].lower() not in _EXT:
                    continue
                to = os.path.join(dest, sub, folder, name_of(name))
                os.replace(os.path.join(src_dir, name), to)
                if os.path.getsize(to) > FAT32_MAX:
                    big.append(os.path.relpath(to, out_dir))
    for r, _, fs in os.walk(dest):
        total += sum(os.path.getsize(os.path.join(r, f)) for f in fs)
    return dest, total, big
