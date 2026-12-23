"""Writing a built disc image to a DVD (Build > Output: DVD disc, `oncemore burn`).

macOS uses `hdiutil burn` with -forceclose, so the disc is closed (no later
sessions), as DVD players expect. Elsewhere it is growisofs (dvd+rw-tools)
with -dvd-compat, which also closes the disc. Windows has its own "Burn disc
image" for the ISO.

A dual-layer image is given its layer break (growisofs
-use-the-force-luke=break:N): the one the build chose, or else the first
chapter that can be one (layerbreak.py). hdiutil has no such option and
chooses the place itself.

Before burning, an image bigger than the largest disc of its kind is
refused; after a failed burn the log stays and a hint is chosen from its
words (PROBLEMS; DECISIONS §186).
"""

import contextlib
import os
import re
import struct
import sys
import threading
import time

from . import later, layerbreak, tools
from .errors import Cancelled, MissingToolsError, OncemoreError, ToolFailedError
from .project import CAPACITY as DVD_CAPACITY

DEVICES = ("/dev/dvd", "/dev/sr0")   # where Linux usually has the first DVD writer


# a burn's speed: "max" or a whole number from 1x (DECISIONS §200); the
# writer goes no faster than it can, so there is no highest (§315)


def check_speed(speed):
    """A burn speed as given ("max", a number, None: the writer's own) made
    "max", an int or None; anything else is refused."""
    if speed in (None, ""):
        return None
    if str(speed).strip().lower() == "max":
        return "max"
    try:
        n = int(str(speed).strip().rstrip("xX"))
    except ValueError:
        n = None
    if n is None or n < 1:
        raise OncemoreError(f"a burn speed is max or a whole number from 1, not {speed!r}",
                            code="burn_speed", params={"speed": str(speed)})
    return n


def command(iso, device=None, layer_break=None, speed=None, test=False):
    """The command that writes `iso` (an absolute path) to a DVD, with the
    layer break at sector `layer_break` (growisofs), at `speed` ("max" or
    a number; None: the writer chooses, as before 1.6.7). hdiutil takes
    -speed max or a number; growisofs -speed=N, and goes as fast as it can
    without one. `test`: a test write, the laser off (hdiutil -testburn,
    which its man page gives as "don't turn on laser"; with -noverifyburn,
    as nothing is written to read back; DECISIONS §231). growisofs has no
    documented test mode, so a test write needs a Mac."""
    speed = check_speed(speed)
    if tools.is_macos():
        cmd = [tools.find("hdiutil") or "hdiutil", "burn", iso, "-forceclose"]
        if speed is not None:
            cmd += ["-speed", str(speed)]
        if test:
            cmd += ["-testburn", "-noverifyburn"]
        return cmd + ["-device", device] if device else cmd
    if test:
        raise OncemoreError("a test write needs a Mac (hdiutil burn -testburn); growisofs "
                            "has no documented test mode", code="burn_test_mac")
    if sys.platform.startswith("win"):
        raise OncemoreError("oncemore cannot burn discs on Windows",
                            hint="Right-click the .iso in Explorer and choose "
                                 "\"Burn disc image\".")
    exe = tools.find("growisofs")
    if exe is None:
        raise MissingToolsError("burning a DVD needs growisofs",
                                hint="Install dvd+rw-tools (Debian / Ubuntu: "
                                     "sudo apt install growisofs).")
    if device is None:
        device = next((d for d in DEVICES if os.path.exists(d)), None)
        if device is None:
            raise OncemoreError("no DVD writer found (looked for " + ", ".join(DEVICES) + ")",
                                hint="Connect a DVD writer, or name its device.", code="no_burner")
    lb = [f"-use-the-force-luke=break:{layer_break}"] if layer_break else []
    sp = [f"-speed={speed}"] if isinstance(speed, int) else []
    return [exe, "-dvd-compat", *lb, *sp, "-Z", f"{device}={iso}"]


# hdiutil's list (§477): a line for each writer, "<vendor> <product> via <bus>
# (<how far Apple supports it>)", and the path in the I/O Registry that
# -device takes on a line of its own. -device looks a writer up by that path
# alone: given anything else it says "no CD/DVD drives present".
MAC_PATH = re.compile(r"IO[A-Za-z]+:/")
MAC_NAME = re.compile(r"(.+) via (\S+) \(\w+\)")


def parse_hdiutil_list(text):
    """The writers in the output of `hdiutil burn -list`: "device" is the path
    -device takes (the writer's own line when the list gives no path: `burn`
    then leaves -device out), "name" what to show. Indented `Key: Value` lines
    (Vendor, Product), as read before 1.6.30, name a writer too."""
    out = []
    for line in text.splitlines():
        said = line.strip()
        if not said:
            continue
        if MAC_PATH.match(said):
            if out and not out[-1]["path"]:
                out[-1]["path"] = said
            else:
                out.append({"line": said, "path": said, "info": {}})
        elif not line[:1].isspace():
            out.append({"line": said, "path": "", "info": {}})
        elif out and ":" in said:
            key, _, value = said.partition(":")
            out[-1]["info"][key.strip().lower()] = value.strip()
    drives = []
    for d in out:
        info, m = d["info"], MAC_NAME.fullmatch(d["line"])
        name = " ".join(x for x in (info.get("vendor"), info.get("product")) if x) or \
            (f"{' '.join(m[1].split())} ({m[2]})" if m else d["line"])
        drives.append({"device": d["path"] or d["line"], "name": name})
    return drives


def mac_device(device, found):
    """What -device is given for the writer `device`, chosen from the list
    `found` or named by hand: its path; None, to leave -device out, when it is
    the only writer there is (hdiutil then uses it, whatever the list says of
    it) or when no path is known for it."""
    if not device:
        return None
    named = [d for d in found if device in (d["device"], d["name"])]
    if named and len(found) == 1:
        return None
    path = named[0]["device"] if named else device
    return path if "/" in path else None


def drives(sysfs="/sys/block", run=None):
    """The disc writers this computer reports, for the app's drive field:
    [{"device": what `command` takes, "name": what to show}], an empty list
    when it reports none or cannot say. macOS: `hdiutil burn -list` (the same
    program burn uses, so its device paths are what `-device` takes); Linux:
    the optical drives under /sys/block (sr0, sr1, ...), else the usual
    names in DEVICES that exist."""
    if tools.is_macos():
        import subprocess
        try:
            text = (run or (lambda cmd: subprocess.run(
                cmd, capture_output=True, text=True, timeout=20).stdout))(
                [tools.find("hdiutil") or "hdiutil", "burn", "-list"])
        except (OSError, subprocess.SubprocessError):
            return []
        return parse_hdiutil_list(text or "")
    if sys.platform.startswith("win"):
        return []
    found = []
    try:
        names = sorted((n for n in os.listdir(sysfs) if re.fullmatch(r"sr\d+", n)),
                       key=lambda n: int(n[2:]))
    except OSError:
        names = []
    for n in names:
        words = []
        for part in ("vendor", "model"):
            try:
                with open(os.path.join(sysfs, n, "device", part), encoding="utf-8",
                          errors="replace") as f:
                    words.append(f.read().strip())
            except OSError:
                pass
        device = "/dev/" + n
        label = " ".join(w for w in words if w)
        found.append({"device": device, "name": f"{label} ({device})" if label else device})
    if not found:
        found = [{"device": d, "name": d} for d in DEVICES if os.path.exists(d)]
    return found


def image_kind(iso):
    """"dvd" or "bluray" for a disc image whose kind can be told cheaply,
    else None. An ISO 9660 root with VIDEO_TS or BDMV says it; an image with
    UDF only (oncemore's Blu-ray images) says it by its UDF revision: 2.50
    or later is a BD-ROM's (a DVD-Video's is 1.02)."""
    S = layerbreak.SECTOR
    try:
        with open(iso, "rb") as f:
            f.seek(16 * S)
            pvd = f.read(S)
            if pvd[:6] == b"\x01CD001":
                root = pvd[156:190]
                names = {n for n, _, _, d in layerbreak._records(
                    f, layerbreak._u32(root, 6), min(layerbreak._u32(root, 14), 64 * S)) if d}
                if "VIDEO_TS" in names:
                    return "dvd"
                if "BDMV" in names:
                    return "bluray"
            # the UDF Logical Volume Descriptor (tag 6): its domain identifier
            # (ECMA-167 3/10.6.5, at byte 216) ends in the UDF revision
            f.seek(256 * S)
            avdp = f.read(S)
            if len(avdp) < 24 or struct.unpack_from("<H", avdp, 0)[0] != 2:
                return None
            length, loc = struct.unpack_from("<II", avdp, 16)
            for i in range(min(max(1, length // S), 64)):
                f.seek((loc + i) * S)
                d = f.read(S)
                if len(d) < 248:
                    return None
                tag = struct.unpack_from("<H", d, 0)[0]
                if tag == 6 and d[217:236].rstrip(b"\0") == b"*OSTA UDF Compliant":
                    rev = struct.unpack_from("<H", d, 240)[0]
                    return "bluray" if rev >= 0x0250 else "dvd" if rev else None
                if tag == 8:
                    break
    except (OSError, struct.error, IndexError):
        return None
    return None


def image_info(iso):
    """What the app shows before burning an image: its size and kind."""
    return {"path": iso, "bytes": os.path.getsize(iso), "kind": image_kind(iso)}


def _gb(n):
    return f"{n / 1e9:.1f} GB"


def image_bytes(iso):
    """How many bytes a disc image says it has: its ISO 9660 volume, else its UDF partition's end. None: it says
    neither, so it is no disc image."""
    S = layerbreak.SECTOR
    with open(iso, "rb") as f:
        def sector(n):
            f.seek(n * S)
            return f.read(S)
        pvd = sector(16)
        if len(pvd) == S and pvd[1:6] == b"CD001":
            return struct.unpack_from("<I", pvd, 80)[0] * S if pvd[0] == 1 else 0
        avdp = sector(256)
        if len(avdp) < S or struct.unpack_from("<H", avdp, 0)[0] != 2:
            return None
        length, loc = struct.unpack_from("<II", avdp, 16)
        for i in range(min(max(1, length // S), 64)):
            d = sector(loc + i)
            if len(d) == S and struct.unpack_from("<H", d, 0)[0] == 5:      # (a Partition Descriptor, ECMA-167 3/10.5)
                start, n = struct.unpack_from("<II", d, 188)
                return (start + n) * S
        return 0


def check_whole(iso):
    """Refuse what would only use up a blank disc: a file that is no disc image, and an image that was copied by half
    (§517). A drive reads a disc a few sectors short at its end, so that much may be missing."""
    from .discread import cut_off
    need = image_bytes(iso)
    if need is None:
        name = os.path.basename(iso)
        raise OncemoreError(f"{name} is not a disc image", hint="Choose the .iso file a disc build made, or another "
                            "disc image, then try again.", code="burn_no_image", params={"file": name})
    if need - 150 * layerbreak.SECTOR > os.path.getsize(iso):
        raise cut_off(iso, need)


def check_size(iso, kind, rep=None):
    """Refuse an image bigger than the largest disc of its kind (DVD9,
    BD50: the project's own targets); warn when it needs the dual-layer one."""
    from .bluray import CAPACITY as BD_CAPACITY
    size = os.path.getsize(iso)
    if kind == "bluray":
        one, two, names = BD_CAPACITY["BD25"], BD_CAPACITY["BD50"], ("BD25", "BD50")
    elif kind == "dvd":
        one, two, names = DVD_CAPACITY["DVD5"], DVD_CAPACITY["DVD9"], ("DVD5", "DVD9")
    else:                        # (not told: bigger than any disc oncemore burns)
        one = two = BD_CAPACITY["BD50"]
        names = ("BD50", "BD50")
    disc = {"DVD9": "a dual-layer DVD (DVD9)", "BD50": "a dual-layer Blu-ray (BD50)"}[names[1]]
    if size > two:
        raise OncemoreError(
            f"{os.path.basename(iso)} is {_gb(size)}, more than {disc} holds ({_gb(two)})",
            hint="Build the disc smaller: shorter titles or a lower bitrate.",
            details={"problem": "too_big", "bytes": size, "capacity": two},
            code="burn_too_big", params={"file": os.path.basename(iso), "size": _gb(size),
                                          "disc": names[1], "capacity": _gb(two)})
    if size > one and rep:
        rep.warn(f"{os.path.basename(iso)} is {_gb(size)}: it needs a dual-layer blank "
                 f"({names[1]}); a single-layer one ({names[0]}) holds {_gb(one)}")
    return size


# What a failed burn's log says, matched loosely. Apple's and growisofs's
# exact wording is not documented anywhere we rely on, so these are plain
# words any burner uses, not messages copied from one; a log that matches
# none gets the general hint. Checked in this order (the first match wins).
PROBLEMS = [
    # no writer: "no device", "no burner", "no CD/DVD drives present", "could not find ... device"
    ("no_writer", r"\bno (?:cd/dvd )?(?:device|burner|drive|writer|recorder)s?\b|"
                  r"(?:could not|couldn't|unable to) find (?:a |the |any )?"
                  r"(?:device|burner|drive|writer|recorder)",
     "No disc writer was found. Connect the writer (and switch it on), or name it as the "
     "Recorder."),
    # no disc, or one that cannot be written: "no media", "no disc", "not blank",
    # "not writable", "not appendable", "not recognized as recordable", "read-only"
    ("no_blank", r"\bno (?:media|medium|disc|disk)\b|\bnot (?:blank|empty|writ(?:e)?able|"
                 r"appendable|recordable|recognized as recordable)\b|read-only|\bwrite.?protect",
     "There is no blank disc in the writer, or the disc cannot be written. Insert a new "
     "blank disc (a DVD-R / DVD+R, or a BD-R for a Blu-ray image)."),
    # the disc is too small: "not enough space", "insufficient space", "too large", "capacity",
    # and growisofs's "<n> blocks are free, <m> to be written"
    ("too_small", r"not enough (?:space|room|capacity)|insufficient (?:space|capacity)|"
                  r"\btoo (?:big|large|small)\b|exceeds? (?:the )?(?:\w+ )?capacity|"
                  r"\bblocks are free\b",
     "The image does not fit on this disc. A DVD image over 4.7 GB needs a dual-layer "
     "blank (DVD+R DL); a Blu-ray image over 25 GB needs a BD-R DL."),
    # the written disc did not read back the same: "verify", "verification"
    # (hdiutil burn checks the disc after writing unless told -noverifyburn,
    # which oncemore never passes; a failure before that stage matches one of
    # the problems above first)
    ("verify", r"\bverif(?:y|ying|ication|ied)\b",
     "The disc was written but did not read back correctly. Throw it away and try another "
     "blank disc, if you can of another brand, and at a lower speed."),
    # another program has the writer: "busy", "in use"
    ("busy", r"\bbusy\b|\bin use\b",
     "The writer is busy. Close any other program that uses it (a disc burning app, the "
     "Finder burning a folder) and try again."),
]


def failure_hint(text, log=None):
    """(problem, hint) for the output of a failed burn."""
    low = (text or "").lower()
    for problem, pattern, hint in PROBLEMS:
        if re.search(pattern, low):
            return problem, hint
    # (without a log, the command line prints the writer's output before the
    # hint: DECISIONS §198)
    where = f"; the full log is at {log}" if log else "; the writer's output is above"
    return "other", f"Try another blank disc, at a lower speed{where}."


# How far a burn has got, read from the burner's output as it comes
# (DECISIONS §188). Neither hdiutil's nor growisofs's progress lines are
# documented anywhere relied on, so only two plain forms are read, the
# first in a line: "PERCENT:<number>" (the form hdiutil's man page gives
# for its -puppetstrings output; oncemore does not pass that option, so it
# is read only if it appears) and a number followed by "%" (growisofs's
# "(26.3%)"; a later percentage in the same line, such as its buffer fill,
# is not read). A number outside 0..100 (hdiutil's -1: "not known") is no
# progress. A burner that prints neither leaves the app showing "Burning…"
# with the time gone by.
BURN_PROGRESS = re.compile(r"PERCENT:\s*(-?\d+(?:\.\d+)?)|(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*%")


# What else growisofs's progress line says (DECISIONS §257), in the form
# oncemore's tests have always pinned for it:
#   "  1234/5678 ( 26.3%) @2.4x, remaining 5:12 RBU 100.0% UBU  99.8%"
# the bytes written of all, the speed (times the disc's 1x), and how full
# its own ring buffer (RBU) and the drive's buffer (UBU) are. Each part is
# read only when it is there; hdiutil says none of them (no form of its
# output is relied on but PERCENT, above).
BURN_DETAIL = re.compile(r"(?<!\d)(\d+)/(\d+)\s*\(\s*\d{1,3}(?:\.\d+)?%\)"
                         r"(?:\s*@\s*(\d+(?:\.\d+)?)x)?")
BURN_BUFFER = re.compile(r"\b(RBU|UBU)\s+(\d{1,3}(?:\.\d+)?)%")


def detail_of(text):
    """What a line of burner output says besides its percentage: `written`
    and `total` bytes, `speed` (×) and the buffers' fill, `ring_buffer` and
    `unit_buffer` (percent); only the parts the line has, or {}."""
    out = {}
    m = BURN_DETAIL.search(text or "")
    if m:
        written, total = int(m.group(1)), int(m.group(2))
        if 0 < total and written <= total:
            out.update(written=written, total=total)
        if m.group(3) is not None:
            out["speed"] = float(m.group(3))
    for name, value in BURN_BUFFER.findall(text or ""):
        if float(value) <= 100:
            out["ring_buffer" if name == "RBU" else "unit_buffer"] = float(value)
    return out


def progress_of(text):
    """The fraction (0..1) a line of burner output says is done, or None."""
    m = BURN_PROGRESS.search(text or "")
    if not m:
        return None
    value = float(m.group(1) if m.group(1) is not None else m.group(2))
    if not 0.0 <= value <= 100.0:
        return None
    return value / 100.0


def find_layer_break(iso, rep=None):
    """The first chapter of a dual-layer DVD image that can be its layer
    break (its sector), or None for an image that fits on one layer or is
    not a DVD-Video image."""
    try:
        chapters, total = layerbreak.iso_chapters(iso)
    except (OncemoreError, OSError, IndexError, KeyError, ValueError):
        return None
    if not layerbreak.needed(total):
        return None
    try:
        return layerbreak.pick(chapters, total)[1]
    except OncemoreError as e:
        if rep:
            rep.warn(f"{e.message}; the writer will put the layer break in the middle")
        return None


# How long a burn told to wait for a blank disc (the copies after the first,
# burned by themselves: DECISIONS §233) waits, and how often it tries.
WAIT_BLANK = 30 * 60
WAIT_BLANK_EVERY = 5.0
BURNING_AFTER = 8.0


def verifies(cmd):
    """Whether the burn `cmd` checks the disc after writing it: hdiutil
    reads the disc back and compares it with the image unless told
    -noverifyburn (its man page: "verify defaults to on"); growisofs does
    not (DECISIONS §230)."""
    return (len(cmd) > 1 and os.path.basename(cmd[0]) == "hdiutil" and cmd[1] == "burn"
            and "-noverifyburn" not in cmd and "-testburn" not in cmd)


def burn(iso, rep, device=None, log=None, layer_break="auto", speed=None, test=False,
         wait_blank=None, item=None):
    """Write the disc image `iso` to a blank DVD in the writer. `layer_break`:
    a sector, "auto" (found in the image) or None; `speed`: "max", a
    number or None (the writer chooses); `test`: a test write, the laser off
    (§231); `wait_blank`: seconds to wait for a blank disc when there is
    none, trying again every few seconds (§233); `item`: the name its steps
    and progress carry (the device, when several writers burn at once:
    §232)."""
    speed = check_speed(speed)
    iso = os.path.abspath(iso)
    if not os.path.isfile(iso):
        raise OncemoreError(f"no disc image at {iso}", code="file_not_found", params={"file": iso})
    check_whole(iso)
    check_size(iso, image_kind(iso), rep)
    if isinstance(layer_break, int) and layer_break * layerbreak.SECTOR >= os.path.getsize(iso):
        raise OncemoreError(f"--layer-break {layer_break}: the image ends before it "
                            f"({os.path.getsize(iso) // layerbreak.SECTOR} sectors)")
    if layer_break == "auto":
        layer_break = find_layer_break(iso, rep)
    if layer_break and tools.is_macos():
        rep.warn("hdiutil chooses the layer break of a dual-layer disc itself")
    # (test only when asked: the call is otherwise as before)
    writer = mac_device(device, drives()) if device and tools.is_macos() else device
    cmd = command(iso, writer, layer_break, speed, **({"test": True} if test else {}))
    what = ("Test write (the laser off)" if test else "Burning the disc") + \
        (f" ({item})" if item else "")
    deadline = None if not wait_blank else time.monotonic() + wait_blank
    rep.step("burn", what, item=item)
    waiting = None
    while True:
        # (while waiting, a try that has not failed after a few seconds has
        # found a blank disc: the step is said again then, not at each try)
        timer = None
        if waiting:
            timer = threading.Timer(BURNING_AFTER, rep.step, ("burn", what), {"item": item})
            timer.daemon = True
            timer.start()
        try:
            _run(cmd, iso, device, rep, log, item)
            break
        except ToolFailedError as e:
            # (no blank disc yet: the person is changing it; tried again
            # until the time is up, then said as before)
            if (deadline is None or e.details.get("problem") != "no_blank"
                    or time.monotonic() > deadline):
                raise
            if timer is None or not timer.is_alive():
                waiting = True
                rep.step("wait_disc", "Waiting for a blank disc in the writer"
                         + (f" ({item})" if item else ""), item=item)
            later.pause(WAIT_BLANK_EVERY)
        finally:
            if timer is not None:
                timer.cancel()
    out = {"burned": iso, "device": device, "burn_layer_break": layer_break,
           **({"speed": speed} if speed is not None else {})}
    if test:
        out["test"] = True
    elif verifies(cmd):
        out["verified"] = True
    return out


def _run(cmd, iso, device, rep, log, item):
    start = time.monotonic()
    try:
        size = os.path.getsize(iso)
    except OSError:
        size = 0

    def output(text):
        f = progress_of(text)
        if f is None:
            return
        # (what the writer said besides the percentage, and the average rate
        # since it was started: the bytes it says it wrote, else the image's
        # size times the fraction; §257)
        detail = detail_of(text)
        took = time.monotonic() - start
        done = detail.get("written", f * size)
        if took >= 1 and done > 0:
            detail["rate"] = int(done / took)
        rep.progress("burn", f, item=item, **({"detail": detail} if detail else {}))
    try:
        # (never paused, never at a lower priority: a writer stopped half
        # way spoils the disc; §236)
        tok = tools.current_token()
        with tok.unpausable() if tok is not None else contextlib.nullcontext():
            tools.run(cmd, log=log, what="burning the disc", on_output=output)
    except Cancelled as e:
        raise Cancelled(
            "Burning was stopped before the end: the disc may be unusable",
            hint="Try the disc in a player or a computer; if it does not play, throw it away "
                 "and burn the image again on a new blank disc.",
            details={"problem": "burn_stopped", "image": iso}) from e
    except ToolFailedError as e:
        # (the raw output stays: the log file and its tail; a hint is added)
        text = e.details.get("output") or ""
        if e.details.get("log"):
            try:
                with open(e.details["log"], encoding="utf-8", errors="replace") as f:
                    text = f.read()
                # (not the command the log starts with: the image's own
                # name can hold a word a hint is chosen by, "Busy Bees"; §191)
                # (only the paths: on a Mac the command's own words, "burn",
                # are in the writer's messages too)
                for arg in filter(None, (iso, os.path.dirname(iso), device)):
                    text = text.replace(str(arg), " ")
            except OSError:
                pass
        problem, hint = failure_hint(text, e.details.get("log"))
        # (the burn is what failed, whatever the writer's words: §198)
        message = e.message if e.code in (None, "tool_failed") else "burning the disc failed"
        raise ToolFailedError(message, hint=hint, details=dict(e.details, problem=problem, image=iso),
                              code="burn_failed", params={"problem": problem}) from e


def burn_many(iso, rep, devices, log=None, **kw):
    """The same image burned on several writers at once (`oncemore burn
    --device A --device B`; DECISIONS §232): one burn.burn per device, each
    in its own thread with its steps and progress named by the device, a
    log of its own beside `log` (burn-<n>.log), and all of them stopped
    by one Cancel (Ctrl-C). Every writer is waited for; then a failure on
    any of them is raised, naming each one that failed."""
    if len(set(devices)) != len(devices):
        raise OncemoreError("each writer can be named only once")
    results = [None] * len(devices)

    def one(i, device):
        try:
            lg = None if not log else f"{os.path.splitext(log)[0]}-{i + 1}.log"
            results[i] = burn(iso, rep, device=device, log=lg, item=device, **kw)
        except OncemoreError as e:
            results[i] = e
        except Exception as e:  # (said with the others, not lost in a thread)
            results[i] = OncemoreError(f"internal error: {e}")
    threads = [threading.Thread(target=tools.carry(one), args=(i, d), daemon=True)
               for i, d in enumerate(devices)]
    for t in threads:
        t.start()
    for t in threads:
        while t.is_alive():
            t.join(0.2)                  # (Ctrl-C reaches the main thread)
    failed = [(d, r) for d, r in zip(devices, results) if isinstance(r, OncemoreError)]
    each = [dict(r, ok=True) if not isinstance(r, OncemoreError)
            else {"device": d, "ok": False, "message": r.message, "hint": r.hint,
                  **({"problem": r.details["problem"]} if "problem" in r.details else {})}
            for d, r in zip(devices, results)]
    if failed:
        if all(isinstance(r, Cancelled) for _, r in failed):
            raise failed[0][1]
        raise OncemoreError(
            f"burning failed on {len(failed)} of {len(devices)} writers: "
            + "; ".join(f"{d}: {r.message}" for d, r in failed),
            hint=failed[0][1].hint, details={"writers": each})
    return {"burned": os.path.abspath(iso), "writers": each,
            **({"test": True} if kw.get("test") else {}),
            **({"verified": True} if all(r.get("verified") for r in each) else {})}
