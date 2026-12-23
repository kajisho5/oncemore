#!/usr/bin/env python3
"""Reference outputs: build fixed projects and compare what they make with
tests/golden/manifest.json (DECISIONS §387).

    python tools/golden.py check                 (build, compare, exit 0 on a match)
    python tools/golden.py record                (build, write the manifest)
    python tools/golden.py twice                 (build twice, compare the two builds)
    python tools/golden.py list                  (the fixtures)
    python tools/golden.py record --builds-only --out FILE
                                                 (this computer's build answers, to FILE)
    python tools/golden.py merge FILE            (add such a file to the manifest)
    ... --only sample-dvd lib-udfkit-dvd         (some of them)
    ... --keep DIR                               (keep the builds in DIR)

Two kinds of fixture:

* `lib-*`: what the libraries (udfkit, vtskit, bdmvkit, dvdcc) and png4.py
  make from fixed input in Python alone. No ffmpeg is run, so these are the
  same on every computer, and the manifest holds one answer for them.
* the builds (`sample-dvd`, `sample-bluray`, ...): `oncemore init` or
  `oncemore testdisc` and then `oncemore iso` with its work folder kept.
  ffmpeg encodes their pictures and sound, and its output changes with its
  version and the computer, so their answers are kept per ffmpeg (its
  version, the system and the machine: `ffmpeg_key()`). A build with an
  ffmpeg the manifest has no answer for is built and reported, not
  compared; `twice` checks that two builds agree on any computer.
  Another computer's answer is added by running `record --builds-only
  --out FILE` there (CI's macOS job does, and uploads the file) and
  `merge FILE` here.

What is compared, for a build:

* `files`: the SHA-256 of every file of the disc (IFO, BUP, VOB; index.bdmv,
  MovieObject.bdmv, MPLS, CLPI, M2TS), of the ISO, and of the work files
  that go into them (the encoded .mpg, the menus' .sup, the subtitle
  streams); the two work files that name the build's folders
  (navigation.xml, build.json) with those folders replaced by placeholders.
* `pixels`: each PNG of the work folder by its decoded pixels (a PNG's
  bytes depend on the zlib that wrote it, its pixels do not).
* `argv`: every ffmpeg and ffprobe command the build ran, with the build's
  folders replaced by placeholders (<BUILD>, <PROJECT>, <ISO>, ...),
  sorted (titles are encoded side by side, so the order varies).

The commands are caught without changing oncemore: ONCEMORE_FFMPEG and
ONCEMORE_FFPROBE (tools.find) name a small wrapper that writes its argv to a
file and then becomes the real program (os.execv). Nothing runs when the
harness is not used.

What the harness fixes so that a build is the same each time:

* The date in the ISO: udfkit stamps the image with the time it is written
  (`date=None`); the build runs with discimage.write_dvd / write_bluray
  given FIXED_DATE (only in the harness's own process).
* ffmpeg's threads: x264 and the MPEG-2 encoder give other bytes for
  another number of threads, and ffmpeg takes as many as the computer has
  cores; the build runs with ONCEMORE_THREADS=1 (Preferences > Encoder
  threads), so it does not depend on the computer's cores.
* Everything else a build reads from outside: a new encode cache
  (ONCEMORE_CACHE) and settings folder (ONCEMORE_CONFIG) for each build,
  --no-cache, and the built-in ISO writer.
"""

import argparse
import concurrent.futures
import datetime
import difflib
import hashlib
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "tests", "golden", "manifest.json")
FIXED_DATE = datetime.datetime(2000, 1, 1, tzinfo=datetime.timezone.utc)
# the version the test disc's menu shows: a release must not change the
# reference outputs by its number alone (§391)
FIXED_VERSION = "0.0.0"
THREADS = "1"

# name -> what it is. "build" fixtures: the command that makes the project,
# the format, and whether --fast is given.
FIXTURES = {
    "lib-udfkit-dvd": {"kind": "library", "about": "udfkit: a DVD-Video image (UDF 1.02 + ISO 9660) of a fixed tree"},
    "lib-udfkit-bluray": {"kind": "library", "about": "udfkit: a Blu-ray image (UDF 2.50) of a fixed tree"},
    "lib-vtskit-spu": {"kind": "library", "about": "vtskit: subpicture units of fixed overlays"},
    "lib-bdmvkit-graphics": {"kind": "library", "about": "bdmvkit: a PG (.sup) stream and an IG stream of fixed pictures"},
    "lib-dvdcc-captions": {"kind": "library", "about": "dvdcc: line-21 caption user data from a fixed SubRip file"},
    "lib-png4": {"kind": "library", "about": "png4.py: an indexed PNG, by its pixels"},
    "sample-dvd": {"kind": "build", "make": ["init"], "format": "dvd", "fast": False,
                   "about": "oncemore init, as a DVD (2 passes): VIDEO_TS and the ISO"},
    "sample-bluray": {"kind": "build", "make": ["init"], "format": "bluray", "fast": True,
                      "about": "oncemore init, as a Blu-ray (--fast): BDMV and the ISO"},
    "sample-dvd-pal": {"kind": "build", "make": ["init", "--standard", "PAL", "--aspect", "4:3"],
                       "format": "dvd", "fast": True,
                       "about": "oncemore init --standard PAL --aspect 4:3, as a DVD (--fast)"},
    "testdisc-dvd": {"kind": "build", "make": ["testdisc"], "format": "dvd", "fast": True,
                     "about": "oncemore testdisc (subtitles, 5.1, a motion menu, two audio tracks), as a DVD (--fast)"},
}

# work files left out: the logs (times, paths), and what only says what the
# build did with its folders' names in it is compared with them replaced
_SKIP_WORK = ("logs/",)
_NORMALISED = ("navigation.xml", "build.json")


# ------------------------------------------------------------------------------
# PNG pixels (stdlib only)
# ------------------------------------------------------------------------------

def png_pixels(data):
    """A digest of a PNG's pixels: its size, colour type, bit depth, palette
    and transparency, and its rows unfiltered (what the picture is, not how
    zlib and the row filters stored it). None when the PNG is interlaced
    (none of oncemore's are), so the caller compares bytes."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, head, extra = 8, [], None, []
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IHDR":
            head = body
        elif kind == b"IDAT":
            idat.append(body)
        elif kind in (b"PLTE", b"tRNS"):
            extra.append(kind + body)
        elif kind == b"IEND":
            break
    w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", head)
    if interlace:
        return None
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    bits = channels * depth
    bpp = max(1, bits // 8)
    stride = (w * bits + 7) // 8
    raw = zlib.decompress(b"".join(idat))
    out = hashlib.sha256(head[:10] + b"".join(extra))
    prev = bytearray(stride)
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        _unfilter(f, line, prev, bpp)
        out.update(line)
        prev = line
    return out.hexdigest()


def _unfilter(f, line, prev, bpp):
    n = len(line)
    if f == 0:
        return
    if f == 1:
        for i in range(bpp, n):
            line[i] = (line[i] + line[i - bpp]) & 255
    elif f == 2:
        for i in range(n):
            line[i] = (line[i] + prev[i]) & 255
    elif f == 3:
        for i in range(n):
            a = line[i - bpp] if i >= bpp else 0
            line[i] = (line[i] + ((a + prev[i]) >> 1)) & 255
    elif f == 4:
        for i in range(n):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
    else:
        raise ValueError(f"PNG row filter {f}")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------------------
# ffmpeg: its key in the manifest, and the wrapper that catches its commands
# ------------------------------------------------------------------------------

def ffmpeg_key(ffmpeg=None):
    """'<version> <system> <machine>', e.g. '6.1.1-3ubuntu5 Linux x86_64':
    the builds' answers are kept under it."""
    sys.path.insert(0, ROOT)
    from oncemore import tools
    exe = ffmpeg or tools.find("ffmpeg")
    if not exe:
        raise SystemExit("ffmpeg is not installed")
    out = subprocess.run([exe, "-hide_banner", "-version"], capture_output=True,
                         text=True, timeout=60).stdout
    m = re.match(r"ffmpeg version (\S+)", out)
    return f"{m.group(1) if m else 'unknown'} {platform.system()} {platform.machine()}"


WRAPPER = r'''#!{python}
# oncemore golden harness: records this command, then becomes {real}
import json, os, sys, time
real = {real!r}
rec = {{"tool": {name!r}, "argv": sys.argv[1:], "cwd": os.getcwd(), "start": time.time()}}
path = os.path.join({logdir!r}, "%d-%d.json" % (os.getpid(), time.monotonic_ns()))
if not {timed}:
    with open(path, "w") as f:
        json.dump(rec, f)
    os.execv(real, [real] + sys.argv[1:])
import signal
pid = os.fork()
if pid == 0:
    os.execv(real, [real] + sys.argv[1:])
for s in (signal.SIGTERM, signal.SIGINT):
    signal.signal(s, lambda n, f: os.kill(pid, n))
while True:
    try:
        _, status, ru = os.wait4(pid, 0)
        break
    except InterruptedError:
        continue
rec.update(end=time.time(), user=ru.ru_utime, sys=ru.ru_stime)
with open(path, "w") as f:
    json.dump(rec, f)
code = os.waitstatus_to_exitcode(status)
sys.exit(code if code >= 0 else 128 - code)
'''


def install_wrappers(folder, logdir, timed=False):
    """Wrappers for ffmpeg and ffprobe in `folder`, logging to `logdir`;
    returns the environment that makes oncemore use them."""
    sys.path.insert(0, ROOT)
    from oncemore import tools
    env = {}
    os.makedirs(logdir, exist_ok=True)
    for name, var in (("ffmpeg", "ONCEMORE_FFMPEG"), ("ffprobe", "ONCEMORE_FFPROBE")):
        real = tools.find(name)
        if not real:
            raise SystemExit(f"{name} is not installed")
        path = os.path.join(folder, name)
        with open(path, "w") as f:
            f.write(WRAPPER.format(python=sys.executable, real=real, name=name, logdir=logdir,
                                   timed=bool(timed)))
        os.chmod(path, 0o755)
        env[var] = path
    return env


def read_commands(logdir):
    out = []
    for n in sorted(os.listdir(logdir)):
        with open(os.path.join(logdir, n)) as f:
            out.append(json.load(f))
    return out


def normalise(text, places):
    """`text` with each of `places` ({path: placeholder}) replaced, longest
    first, in both its given and its real (symlinks resolved) form."""
    pairs = []
    for path, name in places.items():
        for p in {path, os.path.realpath(path)}:
            pairs.append((p, name))
    for p, name in sorted(pairs, key=lambda x: -len(x[0])):
        # (a whole path only: /tmp is not the start of /tmpabc)
        text = re.sub(re.escape(p) + r"(?![A-Za-z0-9_.-])", lambda m: name, text)
    # the 8 random characters of a name tempfile made (mkdtemp, mkstemp):
    # in the temporary folder (oncemore-pipe-XXXXXXXX), or tmpXXXXXXXX anywhere
    text = re.sub(r"(<TEMP>/[^/\s\"']*?)[a-z0-9_]{8}(?=/|$)", r"\1<RANDOM>", text)
    return re.sub(r"\btmp[a-z0-9_]{8}\b", "tmp<RANDOM>", text)


# ------------------------------------------------------------------------------
# the library fixtures
# ------------------------------------------------------------------------------

def _bytes(seed, n):
    """n bytes, the same each time (SHA-256 in counter mode)."""
    out = bytearray()
    k = 0
    while len(out) < n:
        out += hashlib.sha256(f"{seed}/{k}".encode()).digest()
        k += 1
    return bytes(out[:n])


def _tree(root, files):
    for rel, data in files.items():
        p = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)


def _lib_udfkit_dvd(work):
    from oncemore import discimage
    src = os.path.join(work, "dvd")
    _tree(src, {
        "VIDEO_TS/VIDEO_TS.IFO": _bytes("vmg", 2048 * 3),
        "VIDEO_TS/VIDEO_TS.BUP": _bytes("vmg", 2048 * 3),
        "VIDEO_TS/VTS_01_0.IFO": _bytes("vts", 2048 * 5),
        "VIDEO_TS/VTS_01_0.BUP": _bytes("vts", 2048 * 5),
        "VIDEO_TS/VTS_01_1.VOB": _bytes("vob", 2048 * 300),
        "EXTRAS/read me.txt": b"DVD-ROM content\n",
    })
    out = os.path.join(work, "dvd.iso")
    discimage.write_dvd(src, out, "GOLDEN_DVD", date=FIXED_DATE, udf_label="Golden DVD")
    return {"files": {"dvd.iso": sha256_file(out)}}


def _lib_udfkit_bluray(work):
    from oncemore import discimage
    src = os.path.join(work, "bd")
    files = {
        "BDMV/index.bdmv": _bytes("index", 120),
        "BDMV/MovieObject.bdmv": _bytes("mobj", 300),
        "BDMV/PLAYLIST/00001.mpls": _bytes("mpls", 400),
        "BDMV/CLIPINF/00001.clpi": _bytes("clpi", 500),
        "BDMV/STREAM/00001.m2ts": _bytes("m2ts", 6144 * 40),
        "CERTIFICATE/id.bdmv": b"",
    }
    for rel in list(files):
        if rel.count("/") >= 1 and rel.startswith("BDMV/") and not rel.startswith("BDMV/STREAM"):
            files["BDMV/BACKUP/" + rel[5:]] = files[rel]
    _tree(src, files)
    os.makedirs(os.path.join(src, "BDMV", "AUXDATA"), exist_ok=True)
    out = os.path.join(work, "bd.iso")
    discimage.write_bluray(src, out, "GOLDEN_BD", date=FIXED_DATE)
    return {"files": {"bd.iso": sha256_file(out)}}


def _lib_vtskit_spu(work):
    from oncemore._vendor.vtskit import spu
    out = {}
    o = spu.Overlay.from_rects(720, 480, [(100, 200, 400, 240), (100, 260, 400, 300)], code=1)
    out["buttons.spu"] = hashlib.sha256(spu.encode(o)).hexdigest()
    pix = bytes((x // 7 + y // 5) % 4 for y in range(64) for x in range(320))
    o2 = spu.Overlay(320, 64, pix)
    unit = spu.encode(o2, forced=False, colours=(0, 1, 2, 3), contrasts=(0, 15, 15, 15),
                      at=(200, 380), stop=90000 * 3)
    out["subtitle.spu"] = hashlib.sha256(unit).hexdigest()
    return {"files": out}


def _lib_bdmvkit_graphics(work):
    from oncemore._vendor.bdmvkit import formats, igs, pgs
    W, H = 1920, 1080
    rgba = bytearray(W * H * 4)
    for y in range(900, 960):
        for x in range(600, 1320):
            o = (y * W + x) * 4
            edge = y in (900, 959) or x in (600, 1319)
            v = 0 if edge else 255
            rgba[o:o + 4] = bytes((v, v, v, 255))
    pic = pgs.indexed(bytes(rgba), W, H)
    sup = os.path.join(work, "pg.sup")
    pgs.write_sup(sup, [(1.0, 3.5, pic, pgs.palette("#ffffff", "#000000")),
                        (4.0, 6.0, pic, pgs.palette("#ffff00", "#000000"))], (W, H))

    def square(w, h, c):
        return bytes(c) * (w * h)

    buttons = [igs.Button(id="play", x=200, y=800, w=300, h=80,
                          selected=square(300, 80, (255, 200, 0, 255)),
                          normal=square(300, 80, (255, 255, 255, 128)),
                          commands=[bytes(12)], nav={"right": "chapters"}),
               igs.Button(id="chapters", x=600, y=800, w=300, h=80,
                          selected=square(300, 80, (255, 200, 0, 255)),
                          commands=[bytes(12)], nav={"left": "play"})]
    # (the frame rate code of 1080i 29.97)
    ig = igs.ig_stream(buttons, formats.FORMATS[(30000, 1001)][1])
    return {"files": {"pg.sup": sha256_file(sup),
                      "menu.ig": hashlib.sha256(bytes(ig)).hexdigest()}}


def _lib_dvdcc_captions(work):
    from oncemore._vendor.dvdcc import captions, subtitles
    srt = ("1\n00:00:01,000 --> 00:00:03,000\nHello, captions.\n\n"
           "2\n00:00:04,000 --> 00:00:06,500\nA second line\nin two rows.\n\n"
           "3\n00:00:08,000 --> 00:00:09,000\n\u266a music \u266a\n")
    cues = subtitles.parse_srt(srt)
    schedule, notes = captions.from_cues(cues)
    pairs = schedule.pairs(15 * 30)
    data = b"".join(captions.user_data(pairs[i:i + 15]) for i in range(0, len(pairs), 15))
    assert len(notes) == 1, notes           # (the music note has no caption character)
    return {"files": {"captions.userdata": hashlib.sha256(data).hexdigest()}}


def _lib_png4(work):
    from oncemore import png4
    c = png4.Canvas(720, 480)
    c.fill_rect(100, 100, 300, 150, 1)
    c.stroke_rect(90, 90, 310, 160, 2, width=3)
    c.fill_rect(400, 300, 500, 420, 3)
    data = png4.encode_indexed_png(c, [(0, 0, 0, 0), (255, 255, 255, 255), (255, 0, 0, 255),
                                       (0, 128, 255, 200)])
    # (by its pixels only: its bytes depend on the zlib that compressed them)
    return {"pixels": {"menu.png": png_pixels(data)}}


LIBRARY = {
    "lib-udfkit-dvd": _lib_udfkit_dvd,
    "lib-udfkit-bluray": _lib_udfkit_bluray,
    "lib-vtskit-spu": _lib_vtskit_spu,
    "lib-bdmvkit-graphics": _lib_bdmvkit_graphics,
    "lib-dvdcc-captions": _lib_dvdcc_captions,
    "lib-png4": _lib_png4,
}


def run_library(name, work):
    sys.path.insert(0, ROOT)
    os.makedirs(work, exist_ok=True)
    res = LIBRARY[name](work)
    return {k: v for k, v in res.items() if v is not None}


# ------------------------------------------------------------------------------
# the build fixtures
# ------------------------------------------------------------------------------

def _child(argv):
    """`golden.py _oncemore ARGS`: oncemore's command line, with the ISO's
    date and the test disc's version fixed (the harness's builds run in
    this process)."""
    sys.path.insert(0, ROOT)
    from oncemore import cli, discimage, testdisc

    def dated(fn):
        def call(*a, **kw):
            kw.setdefault("date", FIXED_DATE)
            return fn(*a, **kw)
        return call
    discimage.write_dvd = dated(discimage.write_dvd)
    discimage.write_bluray = dated(discimage.write_bluray)
    testdisc.__version__ = FIXED_VERSION
    return cli.main(argv)


def _oncemore(args, env, log):
    full = dict(os.environ)
    for k in ("ONCEMORE_THREADS", "ONCEMORE_CACHE", "ONCEMORE_CACHE_LIMIT", "ONCEMORE_CONFIG"):
        full.pop(k, None)
    full.update(env)
    full["PYTHONPATH"] = ROOT + os.pathsep + full.get("PYTHONPATH", "")
    with open(log, "a") as lf:
        lf.write("$ oncemore " + " ".join(args) + "\n")
        lf.flush()
        p = subprocess.run([sys.executable, os.path.abspath(__file__), "_oncemore"] + list(args),
                           env=full, stdout=lf, stderr=subprocess.STDOUT, timeout=3600)
    if p.returncode != 0:
        with open(log) as f:
            tail = f.read()[-3000:]
        raise RuntimeError(f"oncemore {' '.join(args)} failed (exit {p.returncode}):\n{tail}")


def run_build(name, work):
    """Make the fixture's project in `work`, build its ISO with the work
    folder kept, and return its files, pixels and commands."""
    fx = FIXTURES[name]
    work = os.path.abspath(work)
    os.makedirs(work, exist_ok=True)
    project = os.path.join(work, "project")
    build = os.path.join(work, "build")
    iso = os.path.join(work, "disc.iso")
    cache = os.path.join(work, "cache")
    config = os.path.join(work, "config")
    calls = os.path.join(work, "calls")
    wrappers = os.path.join(work, "bin")
    os.makedirs(config, exist_ok=True)
    os.makedirs(wrappers, exist_ok=True)
    log = os.path.join(work, "oncemore.log")
    env = {"ONCEMORE_CACHE": cache, "ONCEMORE_CONFIG": config, "ONCEMORE_THREADS": THREADS}
    _oncemore([fx["make"][0], project] + fx["make"][1:], env, log)
    env.update(install_wrappers(wrappers, calls))
    args = ["iso", project, "-o", iso, "--build-dir", build, "--format", fx["format"],
            "--iso-tool", "builtin", "--keep-work", "--no-cache"]
    if fx["fast"]:
        args.append("--fast")
    _oncemore(args, env, log)
    # (an ISO's folder is kept in a folder of its own in there; §517)
    own = os.path.join(build, ".disc.oncemore-build")
    if os.path.isdir(own):
        build = own
    places = {build: "<BUILD>", project: "<PROJECT>", iso: "<ISO>", cache: "<CACHE>",
              config: "<CONFIG>", work: "<WORK>", tempfile.gettempdir(): "<TEMP>"}
    return collect(build, iso, read_commands(calls), places)


def collect(build, iso, commands, places):
    files, pixels = {}, {}
    for dirpath, dirnames, filenames in os.walk(build):
        dirnames.sort()
        for n in sorted(filenames):
            path = os.path.join(dirpath, n)
            rel = os.path.relpath(path, build).replace(os.sep, "/")
            if rel.startswith(".work/"):
                rel = "work/" + rel[6:]
                inner = rel[5:]
                if inner.startswith(_SKIP_WORK):
                    continue
                if inner in _NORMALISED:
                    with open(path, encoding="utf-8") as f:
                        text = normalise(f.read(), places)
                    files[rel] = hashlib.sha256(text.encode()).hexdigest()
                    continue
            if n.lower().endswith(".png"):
                with open(path, "rb") as f:
                    px = png_pixels(f.read())
                if px is not None:
                    pixels[rel] = px
                    continue
            files[rel] = sha256_file(path)
    files["image.iso"] = sha256_file(iso)
    argv = sorted(json.dumps([c["tool"]] + [normalise(a, places) for a in c["argv"]],
                             ensure_ascii=False)
                  for c in commands)
    return {"files": files, "pixels": pixels, "argv": argv}


# ------------------------------------------------------------------------------
# record, check, twice
# ------------------------------------------------------------------------------

def load_manifest(path=MANIFEST):
    if not os.path.exists(path):
        return {"library": {}, "builds": {}}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_manifest(data, path=MANIFEST):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data["about"] = ("Reference outputs of tools/golden.py (DECISIONS §387). 'library': "
                     "the same on every computer. 'builds': per ffmpeg (version, system, "
                     "machine). Re-record with: python tools/golden.py record")
    data["fixed_date"] = FIXED_DATE.isoformat()
    data["threads"] = int(THREADS)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, sort_keys=True, ensure_ascii=False)
        f.write("\n")


def run_fixtures(names, root, jobs=2):
    """{name: result} for the fixtures, built in `root/<name>`, `jobs` at a time."""
    out = {}
    lib = [n for n in names if FIXTURES[n]["kind"] == "library"]
    builds = [n for n in names if FIXTURES[n]["kind"] == "build"]
    for n in lib:
        out[n] = run_library(n, os.path.join(root, n))
    with concurrent.futures.ThreadPoolExecutor(max(1, jobs)) as ex:
        futs = {n: ex.submit(run_build, n, os.path.join(root, n)) for n in builds}
        for n in builds:
            out[n] = futs[n].result()
    return out


def compare(name, want, got):
    """Lines saying how `got` differs from `want` (empty: the same)."""
    lines = []
    for part in ("files", "pixels"):
        a, b = want.get(part, {}), got.get(part, {})
        for k in sorted(set(a) | set(b)):
            if k not in b:
                lines.append(f"{name}: {part} {k}: missing (expected {a[k][:16]}…)")
            elif k not in a:
                lines.append(f"{name}: {part} {k}: not in the reference (got {b[k][:16]}…)")
            elif a[k] != b[k]:
                lines.append(f"{name}: {part} {k}: {a[k][:16]}… expected, {b[k][:16]}… made")
    if want.get("argv", []) != got.get("argv", []):
        lines.append(f"{name}: the ffmpeg / ffprobe commands differ:")
        for d in difflib.unified_diff(want.get("argv", []), got.get("argv", []),
                                      "reference", "this build", lineterm="", n=0):
            lines.append("    " + d)
    return lines


def reference(manifest, name, key):
    if FIXTURES[name]["kind"] == "library":
        return manifest.get("library", {}).get(name)
    return manifest.get("builds", {}).get(key, {}).get("fixtures", {}).get(name)


BUILDS_FORMAT = "oncemore-golden-builds/1"


def builds_answer(results, key):
    """One computer's answers for the build fixtures, as `record
    --builds-only --out` writes them and `merge` reads them."""
    return {"format": BUILDS_FORMAT, "fixed_date": FIXED_DATE.isoformat(),
            "threads": int(THREADS),
            "builds": {key: {"ffmpeg": key, "fixtures": {
                n: r for n, r in results.items() if FIXTURES[n]["kind"] == "build"}}}}


def merge_answers(manifest, answer):
    """Put a builds_answer into the manifest; returns lines saying what was
    added or replaced. Raises ValueError for a file that is not such an
    answer, or that was made with another date or other threads than this
    harness uses (its hashes would not be comparable)."""
    if not isinstance(answer, dict) or answer.get("format") != BUILDS_FORMAT:
        raise ValueError(f"not a file of `record --builds-only --out` ({BUILDS_FORMAT})")
    if answer.get("fixed_date") != FIXED_DATE.isoformat() or answer.get("threads") != int(THREADS):
        raise ValueError(f"made with date {answer.get('fixed_date')} and {answer.get('threads')} "
                         f"thread(s); this harness uses {FIXED_DATE.isoformat()} and {THREADS}")
    lines = []
    for key, entry in sorted(answer.get("builds", {}).items()):
        fixtures = entry.get("fixtures") or {}
        if not fixtures:
            raise ValueError(f"{key}: no fixtures")
        for n, r in fixtures.items():
            if FIXTURES.get(n, {}).get("kind") != "build":
                raise ValueError(f"{key}: {n} is not a build fixture")
            if not (isinstance(r, dict) and set(r) == {"files", "pixels", "argv"} and r["files"]):
                raise ValueError(f"{key}: {n} is not a build's answer (files, pixels, argv)")
        have = manifest.setdefault("builds", {}).setdefault(key, {"fixtures": {}})
        have["ffmpeg"] = key
        for n, r in sorted(fixtures.items()):
            lines.append(f"{key}: {n} {'replaced' if n in have['fixtures'] else 'added'}")
            have["fixtures"][n] = r
    return lines


def cmd_record(args, names, root):
    key = ffmpeg_key()
    if args.builds_only:
        names = [n for n in names if FIXTURES[n]["kind"] == "build"]
    res = run_fixtures(names, root, args.jobs)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(builds_answer(res, key), f, indent=1, sort_keys=True, ensure_ascii=False)
            f.write("\n")
        print(f"recorded {len(res)} build fixtures (ffmpeg: {key}) in {args.out}; "
              f"add them with: python tools/golden.py merge {args.out}")
        return 0
    manifest = load_manifest(args.manifest)
    for n, r in res.items():
        if FIXTURES[n]["kind"] == "library":
            manifest.setdefault("library", {})[n] = r
        else:
            entry = manifest.setdefault("builds", {}).setdefault(key, {"fixtures": {}})
            entry["fixtures"][n] = r
            entry["ffmpeg"] = key
    save_manifest(manifest, args.manifest)
    print(f"recorded {len(res)} fixtures (ffmpeg: {key}) in {args.manifest}")
    return 0


def cmd_merge(args):
    with open(args.file, encoding="utf-8") as f:
        answer = json.load(f)
    manifest = load_manifest(args.manifest)
    try:
        lines = merge_answers(manifest, answer)
    except ValueError as e:
        print(f"{args.file}: {e}", file=sys.stderr)
        return 2
    save_manifest(manifest, args.manifest)
    for line in lines:
        print(line)
    print(f"merged into {args.manifest}")
    return 0


def cmd_check(args, names, root):
    key = ffmpeg_key()
    manifest = load_manifest(args.manifest)
    res = run_fixtures(names, root, args.jobs)
    problems, unchecked, differ = [], [], set()
    for n in names:
        want = reference(manifest, n, key)
        if want is None:
            unchecked.append(n)
            continue
        found = compare(n, want, res[n])
        if found:
            differ.add(n)
        problems += found
    for line in problems:
        print(line)
    for n in unchecked:
        print(f"{n}: no reference for ffmpeg {key!r}: built, not compared "
              f"(`record` keeps one)")
    ok = len(names) - len(unchecked) - len(differ)
    print(f"{ok} of {len(names)} fixtures match (ffmpeg: {key})")
    if problems:
        return 1
    return 3 if (unchecked and args.strict) else 0


def cmd_twice(args, names, root):
    a = run_fixtures(names, os.path.join(root, "first"), args.jobs)
    b = run_fixtures(names, os.path.join(root, "second"), args.jobs)
    problems = []
    for n in names:
        problems += compare(n, a[n], b[n])
    for line in problems:
        print(line)
    print("the two builds are the same" if not problems else "the two builds differ")
    return 1 if problems else 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["_oncemore"]:
        return _child(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=("record", "check", "twice", "list", "merge"))
    ap.add_argument("file", nargs="?", help="merge: a file `record --builds-only --out` wrote")
    ap.add_argument("--builds-only", action="store_true",
                    help="record: the build fixtures only (this computer's ffmpeg), not lib-*")
    ap.add_argument("--out", metavar="FILE",
                    help="record --builds-only: write the answers to FILE, not into the manifest")
    ap.add_argument("--only", nargs="+", metavar="FIXTURE", help="these fixtures (default: all)")
    ap.add_argument("--manifest", default=MANIFEST)
    ap.add_argument("--keep", metavar="DIR", help="build in DIR and keep it")
    ap.add_argument("--jobs", type=int, default=2, help="builds at a time (default 2)")
    ap.add_argument("--strict", action="store_true",
                    help="check: exit 3 when a fixture has no reference for this ffmpeg")
    args = ap.parse_args(argv)
    if args.command == "merge":
        if not args.file:
            ap.error("merge needs the file to merge")
        return cmd_merge(args)
    if args.file:
        ap.error(f"{args.command} takes no file")
    if args.out and not (args.command == "record" and args.builds_only):
        ap.error("--out goes with record --builds-only")
    if args.command == "list":
        for n, fx in FIXTURES.items():
            print(f"{n:22} {fx['kind']:8} {fx['about']}")
        return 0
    names = args.only or list(FIXTURES)
    unknown = [n for n in names if n not in FIXTURES]
    if unknown:
        ap.error(f"no fixture {', '.join(unknown)} (see `list`)")
    run = {"record": cmd_record, "check": cmd_check, "twice": cmd_twice}[args.command]
    if args.keep:
        os.makedirs(args.keep, exist_ok=True)
        return run(args, names, os.path.abspath(args.keep))
    root = tempfile.mkdtemp(prefix="oncemore-golden-")
    try:
        return run(args, names, root)
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
