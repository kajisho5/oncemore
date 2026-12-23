"""Free disk space, checked before a job writes much (DECISIONS §188).

A build that runs out of space stops after an hour of encoding with an
error from ffmpeg or the image writer; this says so before it starts. The
amounts are the bit budget's (the encoded titles not in the cache yet, the
disc folder and the image), so they are estimates: a job is refused only
when the disk has less than the estimate, and warned about when it has less
than MARGIN more.
"""

import os
import shutil

from .errors import OncemoreError

MARGIN = 0.10


def gb(n):
    return f"{n / 1e9:.1f} GB"


def _existing(folder):
    """The folder, or the nearest folder above it that is there (what is
    measured before the folder is made)."""
    folder = os.path.abspath(folder)
    while not os.path.isdir(folder):
        up = os.path.dirname(folder)
        if up == folder:
            break
        folder = up
    return folder


def _known(place):
    """The folder to name for `place`: the one a hidden folder of oncemore's own is in (.NAME.oncemore-build,
    .oncemore-cache), which nobody chose, when it is on the same disk (DECISIONS §514)."""
    up = place.partition(os.sep + ".")[0]
    try:
        return up if up and os.stat(up).st_dev == os.stat(place).st_dev else place
    except OSError:
        return place


def check(needs, reporter=None):
    """`needs`: [(folder, bytes, what)]. Folders on the same disk are added
    up. Raises OncemoreError (details: problem "no_space", needed, free,
    folder) when a disk has less free space than is needed; warns when it
    has less than MARGIN more. Returns [{folder, needed, free}]."""
    disks = {}
    for folder, n, what in needs:
        if not n or n <= 0:
            continue
        place = _existing(folder)
        try:
            dev = os.stat(place).st_dev
        except OSError:
            continue
        d = disks.setdefault(dev, {"folder": place, "needed": 0, "what": []})
        d["needed"] += int(n)
        if what not in d["what"]:
            d["what"].append(what)
    out = []
    for d in disks.values():
        try:
            free = shutil.disk_usage(d["folder"]).free
        except OSError:
            continue
        what, d["known"] = " and ".join(d["what"]), _known(d["folder"])
        if free < d["needed"]:
            raise OncemoreError(
                f"not enough free space: {what} need about {gb(d['needed'])} on the disk of "
                f"{d['known']}, and {gb(free)} is free",
                hint="Make room on that disk (empty the Trash, remove old builds in output/), "
                     "or choose a media cache folder on another disk (Preferences).",
                details={"problem": "no_space", "needed": d["needed"], "free": free,
                         "folder": d["known"]})
        if reporter is not None and free < d["needed"] * (1 + MARGIN):
            reporter.warn(f"little free space: {what} need about {gb(d['needed'])} on the disk "
                          f"of {d['known']}, and {gb(free)} is free")
        out.append({"folder": d["folder"], "needed": d["needed"], "free": free})
    return out
