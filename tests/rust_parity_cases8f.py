"""Step 8f of the Rust port (DECISIONS §423): the cases.

hooks_cases: step 7c's recorded udfkit and dvdcc calls (and the cases made
from them) as `hooks.*`, which the Rust driver runs through oncemore_core's
discimage and captions on the crates.

dvdbuild_cases: build.py's DVD side on projects made of short media ffmpeg
makes (each probed by the real encode.probe, whose answers the cases
give), with a VIDEO_TS the recorded build wrote standing for videots.write.
Every case is a world (a folder each driver copies to the same `run` path
before it runs, so paths, cache keys and file times are the same on both
sides), a project, its operations and the answers. Needs ffmpeg.
"""

import copy
import json
import os
import random
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def C(fn, *args):
    return {"fn": fn, "args": list(args)}


# -- the hooks ---------------------------------------------------------------------------

def record(folder):
    """The test disc built as DVD and as Blu-ray with its library calls
    recorded (tests/rust_parity_libs.py): the recordings' folders."""
    from tests import rust_parity_libs as libs
    saved = libs.BUILDS
    libs.BUILDS = saved[:2]
    try:
        return libs.record_builds(folder)
    finally:
        libs.BUILDS = saved


def hooks_cases(rng, folder, roots):
    from tests import rust_parity_libs as libs
    out = []
    for root in roots:
        rec, _ = libs.recorded(root)
        out += rec + libs.more_cases(root, rec, rng)
    out += libs.caption_cases(roots[0], rng, shutil.which("ffmpeg"))
    names = {"libs.udfkit.image": "hooks.udfkit.image", "libs.dvdcc.captions": "hooks.dvdcc.captions"}
    return [{"fn": names[c["fn"]], "args": c["args"]} for c in out if c["fn"] in names]


# -- the world ---------------------------------------------------------------------------

MEDIA = {
    # name: ffmpeg arguments after the inputs
    "a.mpg": (["-f", "lavfi", "-i", "testsrc=d=2:s=720x480:r=30000/1001", "-f", "lavfi", "-i",
               "sine=d=2:f=440"], ["-target", "ntsc-dvd", "-b:v", "2000k"]),
    "l.mpg": (["-f", "lavfi", "-i", "testsrc=d=2:s=720x480:r=30000/1001", "-f", "lavfi", "-i",
               "sine=d=2:f=440"], ["-target", "ntsc-dvd", "-c:a", "pcm_s16be", "-ar", "48000"]),
    "b.mp4": (["-f", "lavfi", "-i", "testsrc=d=3:s=1280x720:r=30", "-f", "lavfi", "-i", "sine=d=3"],
              ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest"]),
    "c.mkv": (["-f", "lavfi", "-i", "testsrc=d=2:s=640x480:r=25", "-f", "lavfi", "-i",
               "sine=d=2", "-f", "lavfi", "-i", "sine=d=2:f=220"],
              ["-map", "0", "-map", "1", "-map", "2", "-c:v", "mpeg4", "-c:a", "ac3", "-ac:a:0", "6",
               "-ac:a:1", "2", "-shortest"]),
    "d.mkv": (["-f", "lavfi", "-i", "testsrc=d=2:s=720x480:r=30000/1001", "-f", "lavfi", "-i", "sine=d=2"],
              ["-c:v", "mpeg4", "-c:a", "flac", "-sample_fmt", "s32", "-ar", "96000", "-shortest"]),
    "s.wav": (["-f", "lavfi", "-i", "sine=d=4"], []),
    "p.png": (["-f", "lavfi", "-i", "testsrc=d=1:s=640x360"], ["-frames:v", "1"]),
    "short.mp4": (["-f", "lavfi", "-i", "testsrc=d=0.5:s=720x480:r=30000/1001"], ["-c:v", "mpeg4"]),
    "silent.mp4": (["-f", "lavfi", "-i", "testsrc=d=2:s=720x480:r=30000/1001"], ["-c:v", "mpeg4"]),
}

SUBS = {
    "a.srt": "1\n00:00:00,500 --> 00:00:01,500\nHello\n\n2\n00:00:01,600 --> 00:00:09,000\nLate line\n",
    "cap.srt": "1\n00:00:00,200 --> 00:00:01,200\nCaption one\n\n2\n00:00:01,300 --> 00:00:01,900\nTwo\n",
}


def _media(folder):
    os.makedirs(folder, exist_ok=True)
    for name, (inputs, args) in MEDIA.items():
        out = os.path.join(folder, name)
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, *args, out], capture_output=True)
        if r.returncode:
            raise RuntimeError(f"ffmpeg {name}: {r.stderr.decode()[-500:]}")
    for name, text in SUBS.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(text)
    with open(os.path.join(folder, "log.txt"), "w") as f:
        f.write("ffmpeg said no\n")
    with open(os.path.join(folder, "bad.mkv"), "wb") as f:
        f.write(b"not a video")


def _video_ts(folder):
    """A small VIDEO_TS oncemore writes (one title of a.mpg), outside the
    world: videots.write's answer copies it."""
    src = os.path.join(folder, "vts-src")
    shutil.rmtree(src, ignore_errors=True)
    os.makedirs(src)
    shutil.copy(os.path.join(folder, "world", "media", "a.mpg"), os.path.join(src, "a.mpg"))
    with open(os.path.join(src, "p.json"), "w") as f:
        json.dump({"version": 1, "disc": {"label": "TINY", "standard": "NTSC", "aspect": "4:3"},
                   "titles": [{"id": "t1", "source": "a.mpg", "chapters": [0, 1]}]}, f)
    out = os.path.join(folder, "vts")
    r = subprocess.run([sys.executable, "-m", "oncemore", "build", os.path.join(src, "p.json"), "-o", out,
                        "--fast"], capture_output=True, text=True, cwd=ROOT)
    if r.returncode or not os.path.isdir(os.path.join(out, "VIDEO_TS")):
        raise RuntimeError(f"the VIDEO_TS: {r.stdout[-1000:]}{r.stderr[-1000:]}")
    return os.path.join(out, "VIDEO_TS")


def make_world(folder):
    """The world every case copies: media, a VIDEO_TS, the DVD-ROM files,
    and the probes of the media (encode.probe, as JSON)."""
    from oncemore import encode
    from tests.rust_parity_cli8f import plain
    world = os.path.join(folder, "world")
    shutil.rmtree(world, ignore_errors=True)
    _media(os.path.join(world, "media"))
    os.makedirs(os.path.join(world, "rom", "extras"), exist_ok=True)
    with open(os.path.join(world, "rom", "readme.txt"), "w") as f:
        f.write("read me\n")
    with open(os.path.join(world, "rom", "extras", "notes.txt"), "w") as f:
        f.write("notes " * 50)
    os.makedirs(os.path.join(world, "p"), exist_ok=True)
    probes = {}
    for name in sorted(os.listdir(os.path.join(world, "media"))):
        path = os.path.join(world, "media", name)
        try:
            probes[name] = plain(encode.probe(path))
        except Exception as e:          # (a file ffprobe cannot read)
            probes[name] = {"raise": [type(e).__name__, getattr(e, "message", str(e)),
                                      {"code": getattr(e, "code", None), "params": getattr(e, "params", {})}]}
    return world, probes, _video_ts(folder)


# -- the cases ---------------------------------------------------------------------------

FACTS = {"every_file": True, "home": "/home/u"}


def _defaults(world, run, probes, vts):
    """What the build is told when a case says nothing else."""
    m = lambda n: os.path.join(run, "media", n)  # noqa: E731
    tiny = os.path.join(world, "media", "a.mpg")
    d = {
        "tools.version": {"ok": "ffmpeg version 7.0"},
        "tools.has_filter": {"ok": True},
        "tools.has_encoder": {"ok": False},
        "tools.iso_tool": {"ok": ["builtin", None]},
        "encode.longest_gop": {"ok": 15},
        "encode.audio_rates": {"ok": [1509000, 3000000]},
        "encode.encode_title": {"files": [["{arg:out}", tiny]]},
        "menu.disc_font": {"ok": "/fonts/Sans.ttf"},
        "menu.find_font": {"ok": "/fonts/Own.ttf"},
        "menu.link_font": {"ok": "font.ttf"},
        "menu.builder": {"ok": {"font": "/fonts/Sans.ttf", "font_source": "Sans"}},
        "menu.layout": {"ok": [[10, 10, 100, 40]]},
        "menu.highlight_canvas": {"ok": [720, 480]},
        "menu.prepare": {"files": [["{arg:work}/{arg:menu}.mpg", tiny]],
                         "ok": {"buttons": [[10, 10, 100, 40]], "mpg": "{arg:work}/{arg:menu}.mpg",
                                "intro_mpg": None}},
        "menu.encode_transition": {"files": [["{arg:out}", tiny]]},
        "subtitles.colours": {"ok": 4},
        "subtitles.stream_xml": {"ok": "<subpictures/>"},
        "subtitles.mux_streams": {"ok": ["{arg:mpg}", [[16, 128, 128], [235, 128, 128]]]},
        "subtitles.load_subtitles": {"ok": [
            {"start": 0.5, "end": 1.5, "lines": ["Hello"], "position": None, "color": None,
             "style_color": None, "image": None, "area": None},
            {"start": 1.6, "end": 9.0, "lines": ["Late", "line"], "position": None, "color": "#ffff00",
             "style_color": None, "image": None, "area": None}]},
        "subtitles.unfit": {"ok": []},
        "titlebuttons.mux": {"ok": "{arg:mpg}"},
        "videots.write": {"trees": [["{arg:out_dir}/VIDEO_TS", vts]]},
        "bluray.copy_compliance": {"ok": []},
        "bluray.title_max_bps": {"ok": 30000000},
        "bluray.coded_for_fields": {"ok": False},
        "bluray.hd_frame": {"ok": {"height": 1080, "dar": 16 / 9}},
        "bluray.hardware_blocked": {"ok": None},
        "bluray.plan": {"ok": {"max_bps": 20000000, "estimated_bytes": 123456789, "capacity": 25025314816,
                               "total_seconds": 10.0, "warnings": ["bd plan note"]}},
        "build.menu_checks": {"ok": [[], ["menu 'main': a placed note"]]},
    }
    for name, info in probes.items():
        info = json.loads(json.dumps(info).replace(json.dumps(os.path.join(world, "media"))[1:-1],
                                                   json.dumps(os.path.join(run, "media"))[1:-1]))
        d[f"encode.probe|{m(name)}"] = info if "raise" in info else {"ok": info}
    return d


def _title(rng, run, k, kind=None):
    m = lambda n: os.path.join(run, "media", n)  # noqa: E731
    kind = kind or rng.choice(["mpg", "mp4", "mkv51", "deep", "sound", "clips", "short", "silent", "lpcm",
                               "copy", "mpg", "mp4", "clips", rng.choice(["bad", "mpg"])])
    t = {"id": f"t{k}"}
    if kind == "mpg":
        t["source"] = m("a.mpg")
    elif kind == "copy":
        t.update(source=m("a.mpg"), transcode=False)
        if rng.random() < 0.5:
            t["audio"] = {"passthrough": True}
    elif kind == "mp4":
        t["source"] = m("b.mp4")
    elif kind == "mkv51":
        t["source"] = m("c.mkv")
        if rng.random() < 0.5:
            t["audio_tracks"] = [{"stream": 0}, {"stream": 1, "lang": "en"},
                                 *([{"stream": 5}] if rng.random() < 0.3 else [])]
    elif kind == "deep":
        t.update(source=m("d.mkv"), audio={"codec": "lpcm", **({"lpcm_bits": rng.choice([24, 16, "auto"])}
                                                                 if rng.random() < 0.7 else {})})
    elif kind == "lpcm":
        t.update(source=m("l.mpg"), audio={"codec": "lpcm"})
    elif kind == "sound":
        t["source"] = m("s.wav")
        if rng.random() < 0.5:
            t["picture"] = m("p.png")
    elif kind == "clips":
        t["clips"] = [{"source": m("a.mpg"), "in": 0.5}, {"source": m("p.png"), "duration": 2},
                      {"source": m(rng.choice(["b.mp4", "silent.mp4", "a.mpg"])), "transition": "fade"}]
    elif kind == "short":
        t["source"] = m("short.mp4")
    elif kind == "silent":
        t["source"] = m("silent.mp4")
    elif kind == "bad":
        t["source"] = m("bad.mkv")
    if rng.random() < 0.3:
        t["chapters"] = [0, rng.choice([1, 1.5, 30])]
    if rng.random() < 0.2:
        t.setdefault("audio", {})["delay_ms"] = rng.choice([200, 5000])
    if rng.random() < 0.2 and not t.get("audio", {}).get("passthrough"):
        t.setdefault("audio", {}).update(loudness=-20, gain_db=rng.choice([0, 3]))
    if rng.random() < 0.15:
        t["subtitles"] = [{"file": m("a.srt"), "lang": "en"},
                          *([{"file": m("a.srt"), "lang": "ja", "offset": 1.0}] if rng.random() < 0.5 else [])]
    if rng.random() < 0.15:
        t["captions"] = m("cap.srt")
    if rng.random() < 0.12:
        t["angles"] = [m(rng.choice(["a.mpg", "short.mp4", "b.mp4"]))]
    if rng.random() < 0.12:
        t["buttons"] = [{"id": "nx", "label": "Next", "x": 500, "y": 400, "action": "title:t1",
                         "start": rng.choice([0.2, 0.5, 9]),
                         **({"end": rng.choice([1, 9])} if rng.random() < 0.5 else {})}]
    if rng.random() < 0.1:
        t["scan"] = rng.choice(["interlaced", "progressive", "pulldown"])
    return t


def _project(rng, run, n_titles=None, menus=None):
    disc = {"label": rng.choice(["TEST", "Recital 2026"]), "standard": "NTSC",
            "aspect": rng.choice(["16:9", "4:3"]), "target": rng.choice(["DVD5", "DVD5", "DVD9"])}
    if rng.random() < 0.2:
        disc["rom_files"] = [os.path.join(run, "rom", "readme.txt"), os.path.join(run, "rom", "extras")]
    if rng.random() < 0.15:
        disc["video_bitrate"] = rng.choice([3000000, 7000000])
    if rng.random() < 0.1:
        disc["subtitle_style"] = {"font": "/fonts/Own.ttf"}
    titles = [_title(rng, run, k + 1) for k in range(n_titles or rng.randint(1, 3))]
    data = {"version": 1, "disc": disc, "titles": titles}
    if menus is None:
        menus = rng.random() < 0.5
    if menus:
        main = {"id": "main", "buttons": [{"id": f"b{k}", "label": t["id"], "x": 100, "y": 100 + 60 * k,
                                           "action": f"title:{t['id']}"} for k, t in enumerate(titles)]}
        r = rng.random()
        if r < 0.25:
            main["background_video"] = os.path.join(run, "media", rng.choice(["b.mp4", "a.mpg", "bad.mkv"]))
        elif r < 0.4:
            main["audio"] = os.path.join(run, "media", rng.choice(["s.wav", "silent.mp4"]))
            if rng.random() < 0.5:
                main["loop_point"] = rng.choice([1, 3.8])
        data["menus"] = [main]
    if rng.random() < 0.1:
        data["playlists"] = [{"id": "all", "items": [t["id"] for t in titles],
                              "order": rng.choice(["sequential", "shuffle"])}]
    return data


def _case(world, run, probes, vts, data, ops, answers=None, env=None, defaults=None, setup=None):
    d = _defaults(world, run, probes, vts)
    d.update(defaults or {})
    e = {"code": "0123456789abcdef", "slide": "abcdef012345", "limit": [None, 0], "free": 10 ** 12,
         "py311": sys.version_info < (3, 12)}
    e.update(env or {})
    spec = {"world": setup or world, "run": run, "data": data,
            "facts": dict(FACTS, path=os.path.join(run, "p", "project.oncemore.json")),
            "ops": ops, "answers": answers or {}, "defaults": d, "env": e}
    return C("dvdbuild.run", spec)


def dvdbuild_cases(rng, folder):
    world, probes, vts = make_world(folder)
    out = []
    n = [0]

    def run():
        n[0] += 1
        return os.path.join(folder, "run", str(n[0]))

    def add(data, ops, **kw):
        r = run()
        if callable(data):
            data = data(r)
        if callable(ops):
            ops = ops(r)
        out.append(_case(world, r, probes, vts, data, ops, **kw))

    # the check (inspect) of all kinds of projects
    for _ in range(90):
        add(lambda r: _project(rng, r), [{"op": "inspect"}])
    for _ in range(20):
        add(lambda r: _project(rng, r), [{"op": "inspect", "prepare": False}, {"op": "encode_status"}])
    for _ in range(25):
        flags = rng.choice([{"bd": True}, {"bd": True, "web": True}, {"bd": True, "avchd": True}])
        add(lambda r: _project(rng, r), [dict({"op": "inspect"}, **flags)])
    # what the modules say back: refused, odd, a stop
    odd = [
        {"encode.longest_gop": [{"ok": 40}]},
        {"tools.has_filter": [{"ok": False}]},
        {"menu.find_font": [{"raise": ["OncemoreError", "no font has ü", {"hint": "a hint", "code": "font_missing",
                                                                          "params": {"chars": "ü"}}]}]},
        {"build.menu_checks": [{"ok": [[{"path": "menu 'main'", "message": "buttons overlap"}], []]}]},
        {"subtitles.unfit": [{"ok": [1]}]},
        {"tools.check_cancelled": [{"ok": None}, {"raise": ["Cancelled", "stopped"]}]},
        {"subtitles.load_subtitles": [{"ok": []}]},
    ]
    for _ in range(25):
        add(lambda r: _project(rng, r), [{"op": "inspect"}], answers=rng.choice(odd))
    # builds: a folder, again from the cache, with the work kept, fast
    for _ in range(30):
        def ops(r, fast=rng.random() < 0.3, keep=rng.random() < 0.3, again=rng.random() < 0.4,
                cache=rng.random() < 0.85):
            o = {"op": "build", "out_dir": os.path.join(r, "out"), "fast": fast, "keep_work": keep,
                 "cache": cache}
            return [o] + ([o] if again else [])
        add(lambda r: _project(rng, r, n_titles=rng.randint(1, 2)), ops)
    # images: one layer, two, an outside tool, a stop, a failure with its log
    for _ in range(14):
        def ops(r, keep=rng.random() < 0.3):
            return [{"op": "build_iso", "out_iso": os.path.join(r, "out", "disc.iso"), "keep_work": keep,
                     "fast": True}]
        add(lambda r: _project(rng, r, n_titles=1, menus=rng.random() < 0.5), ops)
    add(lambda r: _project(rng, r, n_titles=1, menus=False),
        lambda r: [{"op": "build_iso", "out_iso": os.path.join(r, "out", "disc.iso"), "iso_tool": "genisoimage"}],
        answers={"tools.iso_tool": [{"ok": ["genisoimage", "/usr/bin/genisoimage"]}] * 3,
                 "tools.run": [{"raise": ["ToolFailedError", "genisoimage failed", {"details": {"output": "x"}}]}]})
    for cls in ("Cancelled", "KeyboardInterrupt", "ToolFailedError"):
        add(lambda r: _project(rng, r, n_titles=1, menus=False),
            lambda r, cls=cls: [{"op": "build_iso", "out_iso": os.path.join(r, "out", "disc.iso")}],
            answers={"encode.encode_title": [{
                "files": [[os.path.join("{arg:out}") + ".log", os.path.join(world, "media", "log.txt")]],
                "raise": [cls, "encoding stopped", {"details": {"log": "{arg:out}.log"}}]}]})
    add(lambda r: _project(rng, r, n_titles=1, menus=False),
        lambda r: [{"op": "build", "out_dir": os.path.join(r, "out")}],
        answers={"encode.encode_title": [{
            "files": [["{arg:out}.log", os.path.join(world, "media", "log.txt")]],
            "raise": ["ToolFailedError", "ffmpeg failed", {"details": {"log": "{arg:out}.log"}}]}]})
    add(lambda r: _project(rng, r, n_titles=1, menus=False),
        lambda r: [{"op": "build", "out_dir": os.path.join(r, "out")}],
        answers={"videots.write": [{"raise": ["VtsError", "a cell too long"]}]})
    # a title whose picture ends before its time (chances of their own: the cases after them stay)
    side = random.Random("a title cut short")
    for op in ("build", "transcode"):
        add(lambda r: _project(side, r, n_titles=1, menus=False),
            lambda r, op=op: [{"op": op, **({"out_dir": os.path.join(r, "out")} if op == "build" else {"title_ids": None})}],
            answers={"encode.check_end": [{"raise": ["OncemoreError", "the end is missing", {"code": "title_cut_short"}]}]})
    # files that cannot be read, each told at its place (chances of their own too; §514)
    side = random.Random("files that cannot be read")

    def unread(r):
        m = lambda n: os.path.join(r, "media", n)  # noqa: E731
        d = _project(side, r, n_titles=1, menus=True)
        d["titles"] = [{"id": "t1", "source": m("bad.mkv"), "audio_tracks": [{}, {"source": m("bad.mkv")}, {"source": m("s.wav")}]},
                       {"id": "t2", "clips": [{"source": m("a.mpg")}, {"source": m("bad.mkv"), "in": 1}]},
                       {"id": "t3", "source": m("a.mpg"), "angles": [m("a.mpg"), m("bad.mkv")]},
                       {"id": "t4", "slideshow": {"slides": [{"image": m("p.png")}], "audio": m("bad.mkv"), "fit_to_audio": side.random() < 0.7}}]
        d["menus"] = [{"id": "main", "background_video": m("bad.mkv"), "pages": 2, "buttons": [
            {"id": "a", "label": "A", "x": 100, "y": 100, "action": "title:t1", "transition": m("a.mpg")},
            {"id": "b", "label": "B", "x": 100, "y": 200, "action": "title:t2", "transition": m("bad.mkv")}]},
            {"id": "next", "background": m("p.png"), "audio": m("bad.mkv"), "buttons": [
                {"id": "c", "label": "C", "x": 100, "y": 100, "action": "title:t1", "transition": m("bad.mkv")}]}]
        return d

    def words(r):
        d = _project(side, r, n_titles=2, menus=False)
        for t in d["titles"]:
            t["subtitles"] = [{"file": os.path.join(r, "media", "a.srt"), "lang": x} for x in ("en", "ja")]
        return d
    for flags in ({}, {"prepare": False}, {"bd": True}, {"bd": True, "web": True}, {"bd": True, "avchd": True}):
        add(unread, [dict({"op": "inspect"}, **flags)])
        add(words, [dict({"op": "inspect"}, **flags)],
            answers={"subtitles.load_subtitles": [{"raise": ["ProjectError", "a.srt: bad SRT timing line: 'x'", {}]}]})
    add(unread, [{"op": "inspect"}], answers={"encode.probe": [{"raise": ["ToolFailedError", "ffprobe timed out on it", {}]}]})
    add(lambda r: _project(rng, r, n_titles=1, menus=False),
        lambda r: [{"op": "build", "out_dir": os.path.join(r, "out")}], env={"free": 1000})
    # the image's lock: held by a process that is there, or left by one gone
    for pid in ("1", "999999", "", "x"):
        locked = os.path.join(folder, f"world-lock-{pid or 'empty'}")
        shutil.rmtree(locked, ignore_errors=True)
        shutil.copytree(world, locked)
        os.makedirs(os.path.join(locked, "out"), exist_ok=True)
        with open(os.path.join(locked, "out", ".disc.oncemore-lock"), "w") as f:
            f.write(pid)
        add(lambda r: _project(rng, r, n_titles=1, menus=False),
            lambda r: [{"op": "build_iso", "out_iso": os.path.join(r, "out", "disc.iso")}], setup=locked)
    # the cache: an old entry over the limit, marks of jobs gone and running
    for marks in ([], ["999999-1-1"], ["1-1-1"]):
        cached = os.path.join(folder, f"world-cache-{len(marks)}-{marks[0] if marks else ''}")
        shutil.rmtree(cached, ignore_errors=True)
        shutil.copytree(world, cached)
        store = os.path.join(cached, "p", ".oncemore-cache", "encode")
        os.makedirs(os.path.join(store, ".running"), exist_ok=True)
        for k in range(3):
            path = os.path.join(store, f"{'%032x' % (k + 1)}.mpg")
            with open(path, "wb") as f:
                f.write(b"\0" * (4000 * (k + 1)))
            os.utime(path, (1_000_000 + k, 1_000_000 + k))
        with open(os.path.join(store, "%032x.ref" % 9), "w") as f:
            f.write("%032x" % 1)
        with open(os.path.join(store, "dangling.ref"), "w") as f:
            f.write("nothing")
        for mk in marks:
            open(os.path.join(store, ".running", mk), "w").close()
        add(lambda r: _project(rng, r, n_titles=1, menus=False),
            lambda r: [{"op": "build", "out_dir": os.path.join(r, "out")}], setup=cached,
            env={"limit": [5000, 0.000005]})
    # transcode ahead of the build
    for _ in range(10):
        def ops(r, ids=rng.choice([None, ["t1"], ["t1", "t9"], ["t2"]])):
            return [{"op": "transcode", "title_ids": ids}, {"op": "encode_status"},
                    {"op": "transcode", "title_ids": ids}]
        add(lambda r: _project(rng, r, n_titles=2, menus=False), ops)
    # the navigation scripts compiled where they run
    for script in ("$r = random(3); if ($r == 1) play title:t1; else play stop;", "this is no script",
                   "$n += 1; if ($n >= 3) { play stop; } else play title:t1;", None):
        def data(r, script=script):
            d = _project(rng, r, n_titles=1, menus=True)
            d["menus"] = [{"id": "main", "buttons": [{"id": "go", "label": "Go", "x": 100, "y": 100,
                                                      "action": "commands:s" if script else "title:t1"}]}]
            d["titles"][0]["end_action"] = "commands:s" if script else "stop"
            d["titles"][0].pop("buttons", None)
            if script:
                d["scripts"] = {"s": script}
            return d
        add(data, [{"op": "script_issues"}, {"op": "script_issues", "bd": True}, {"op": "inspect"}])
    return out


def cases(rng, folder=None):
    """Both: the recordings made once (in a new temporary folder when none
    is given, as rust/tools/bench.py asks)."""
    if folder is None:
        import atexit
        import tempfile
        folder = tempfile.mkdtemp(prefix="oncemore-8f-")
        atexit.register(shutil.rmtree, folder, True)
    roots = record(os.path.join(folder, "rec"))
    return hooks_cases(rng, folder, roots) + dvdbuild_cases(rng, folder)
