"""Writing where a person's work is (DECISIONS §517).

A project file is changed by one at a time (the commands, the app and the MCP
server), from what is in it now, in one step, and where a link to it leads.
An output never takes the place of one of the files its project uses, nor of
a folder with something else in it: `output` is asked before anything is made.
"""

import contextlib
import errno
import hashlib
import json
import os
import re
import secrets
import shutil
import threading
import time
import zlib

try:
    import fcntl
except ImportError:             # (no such locks: the revision is compared all the same)
    fcntl = None

from .errors import OncemoreError

BACKUP_DIR = ".oncemore-backup"
BACKUP_KEEP = 30
BACKUP_RE = re.compile(r"^project-\d{8}-\d{6}(-\d+)?\.json$")
WAIT = 10.0                     # seconds one waits for another to be done


# -- the project file --------------------------------------------------------------

def rev(path):
    """The project file's revision: a hash of its bytes ("" without a file)."""
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:20]
    except OSError:
        return ""


_mine = threading.local()


@contextlib.contextmanager
def alone(path):
    """Held while a project file is read, changed and written: the others wait.
    The folder the file is in is locked, so nothing is left in it and the
    system lets go when a program ends. After WAIT seconds (a program that
    hangs), and on a disk without such locks, the work goes on: the revision
    is compared before the file is replaced."""
    folder = os.path.dirname(os.path.realpath(path))
    held = _mine.__dict__.setdefault("folders", set())
    fd = None
    if fcntl and folder not in held:
        with contextlib.suppress(OSError):
            fd = os.open(folder, os.O_RDONLY)
    if fd is None:
        yield
        return
    try:
        end = time.monotonic() + WAIT
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > end:
                    break
                time.sleep(0.02)
            except OSError:
                break
        held.add(folder)
        yield
    finally:
        held.discard(folder)
        os.close(fd)


def fits(path):
    """Whether the disk takes so long a name. The disk is asked: a Mac's count
    255 letters (UTF-16 units), others 255 bytes (DECISIONS §551)."""
    try:
        os.lstat(path)
    except OSError as e:
        return e.errno != errno.ENAMETOOLONG
    except ValueError:              # (a NUL: said where the file is opened)
        pass
    return True


def beside(path, suffix):
    """A file of ours beside `path`: its name and `suffix`, or, where that is
    longer than the disk takes, a short one, the same one each time."""
    if fits(path + suffix):
        return path + suffix
    d, name = os.path.split(path)
    return os.path.join(d, f"{zlib.crc32(os.fsencode(name)):08x}{suffix}")


def numbered(folder, stem, ext, n=1):
    """stem.ext in `folder`, stem-2.ext for `n` = 2 and so on; the stem is cut
    where the whole is longer than the disk takes."""
    tail = ext if n < 2 else f"-{n}{ext}"
    while stem and not fits(os.path.join(folder, stem + tail)):
        stem = stem[:-1]
    return os.path.join(folder, stem + tail)


def put(path, data):
    """`data` as the project file `path`: written whole to a temporary file of
    its own beside the file (the one a link leads to), which then takes its
    place; what could not be written is taken away. Returns its revision."""
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    real = os.path.realpath(path)
    tmp = f"{real}.{os.getpid()}-{secrets.token_hex(6)}.tmp"
    try:
        with open(tmp, "x", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, real)
    except BaseException as e:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        if isinstance(e, OSError):
            e.filename, e.filename2 = path, None        # (the name a person knows)
        raise
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:20]


def backup_order(name):
    """Oldest first: by the time in the name, then -2, -3 ... after it."""
    m = BACKUP_RE.match(name)
    return (name[:23], int(m.group(1)[1:]) if m and m.group(1) else 1)


def backup(path, every=0, keep=BACKUP_KEEP):
    """Keep the project file as it is now (the version a write is about to
    replace) in its folder's BACKUP_DIR: with `every`, at most every so many
    seconds; the newest `keep` are kept. Returns its name (None: not kept)."""
    if not os.path.isfile(path):
        return None
    d = os.path.join(os.path.dirname(path), BACKUP_DIR)
    os.makedirs(d, exist_ok=True)
    names = sorted((n for n in os.listdir(d) if BACKUP_RE.match(n)), key=backup_order)
    now = time.time()
    if names and every and now - os.path.getmtime(os.path.join(d, names[-1])) < every:
        return None
    name = time.strftime("project-%Y%m%d-%H%M%S.json", time.localtime(now))
    if not every:
        # (a backup asked for keeps the one made the same second: -2, -3 ...)
        n = 2
        while os.path.exists(os.path.join(d, name)):
            name = time.strftime(f"project-%Y%m%d-%H%M%S-{n}.json", time.localtime(now))
            n += 1
    shutil.copy2(path, os.path.join(d, name))       # (else the same second: replaced)
    os.utime(os.path.join(d, name), (now, now))
    for old in sorted(set(names) | {name}, key=backup_order)[:-keep]:
        os.remove(os.path.join(d, old))
    return name


def replace(path, data):
    """`data` as the project `path`, the version it replaces (when there is
    one) kept first: its name in BACKUP_DIR, or None."""
    with alone(path):
        kept = None
        with contextlib.suppress(OSError):
            kept = backup(path)         # (one that cannot be written never stops a write)
        put(path, data)
        return kept


def change(path, do, new=None):
    """The project at `path` changed: do(what is in it now) gives (what is to
    be in it, a report). A change somebody else made meanwhile is read and
    done again, never lost. Returns the report and what `replace` kept.
    `new`: what a project that is not there yet is begun with."""
    from .project import read_json
    with alone(path):
        for _ in range(3):
            was = rev(path)
            data, out = do(new() if new and not os.path.exists(path) else read_json(path))
            if rev(path) == was:
                return out, replace(path, data)
    raise OncemoreError(f"{path} is being changed by another program, so nothing was written",
                        hint="Close the program that has it open, then try again.", code="save_conflict")


# -- an output ----------------------------------------------------------------------

# what each kind of output replaces in the folder it is given ("": that folder, whole)
TAKES = {"dvd": ("VIDEO_TS", "AUDIO_TS"), "bluray": ("BDMV", "CERTIFICATE"),
         "avchd": (os.path.join("PRIVATE", "AVCHD", "BDMV"),), "web": ("",), "folder": ()}
WEB = {"disc.js", "index.html", "player.css", "player.js", "menus", "titles", "transitions", ".work", ".DS_Store"}


def _same(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.realpath(a) == os.path.realpath(b)


def _inside(path, folder):
    """Whether `path` is `folder` or in it, by any spelling and through links."""
    at = os.path.realpath(path)
    while not _same(at, folder):
        up = os.path.dirname(at)
        if up == at:
            return False
        at = up
    return True


def folder(path):
    """Refuse a folder that cannot be made: a part of its path is a file."""
    at = os.path.abspath(path)
    while not os.path.lexists(at) and os.path.dirname(at) != at:
        at = os.path.dirname(at)
    if not os.path.isdir(at):
        raise OncemoreError(f"{at} is a file, not a folder", hint="Choose a folder, then try again.",
                            code="not_a_folder", params={"path": at})


def output(path, what="file", project=None, takes=(), name=None):
    """Whether `path` may be written as an output (of `project`): asked by every
    command and by the app before anything is made. `what`: "file", or into a
    folder one of TAKES; `takes`: the names of the files written there; `name`:
    the file name proposed when a folder was given for a file."""
    if what == "file":
        if os.path.isdir(path) or path.endswith(os.sep):
            raise OncemoreError(f"{path} is a folder, and one file is written",
                                hint=f"Give the file a name too: {os.path.join(path, name or 'disc')}",
                                code="is_a_folder", params={"path": path})
        folder(os.path.dirname(os.path.abspath(path)))
        taken = [path]
    else:
        folder(path)
        taken = [os.path.join(path, n) if n else path for n in (*TAKES[what], *takes)]
        if project is not None and what in ("dvd", "bluray"):       # (copied beside the disc's folders)
            taken += [os.path.join(path, os.path.basename(r.rstrip(os.sep))) for r in project.disc.rom_files]
    own = [f for f in (project.path, *project.files) if os.path.exists(f)] if project is not None else []
    # (and as it is written later: "no such folder/../media" leads there all the same)
    for t in [*taken, *(os.path.abspath(t) for t in taken)]:
        for f in own if os.path.lexists(t) else ():
            if _same(f, t):
                raise OncemoreError(f"{t} is a file this project uses, so it is not written over",
                                    hint="Choose another name or folder, then try again.",
                                    code="own_file", params={"path": t})
            if what != "file" and _inside(f, t):
                raise OncemoreError(f"{t} would be replaced, and {f} in it is a file this project uses",
                                    hint="Choose another folder, then try again.",
                                    code="own_file_in", params={"path": t, "file": f})
    if what == "avchd" and os.path.isdir(taken[0]):
        # (a camera writes another version into its index than bdmvkit: its recordings are not ours to remove)
        head = b""
        with contextlib.suppress(OSError), open(os.path.join(taken[0], "INDEX.BDM"), "rb") as f:
            head = f.read(8)
        if head != b"INDX0200":
            raise OncemoreError(f"{taken[0]} holds recordings oncemore did not make, and they would be deleted",
                                hint="Copy them to this computer and empty the card first, or choose another "
                                     "folder, then try again.", code="recordings_there", params={"path": taken[0]})
    if what == "web" and os.path.isdir(path):
        other = sorted(n for n in os.listdir(path) if n not in WEB and not n.startswith("._"))
        if other:
            raise OncemoreError(f"{path} has other files in it ({other[0]}), and a web version takes the place "
                                "of its whole folder", hint="Choose a new folder, then try again.",
                                code="folder_in_use", params={"path": path, "file": other[0]})
