"""Step 9b of the Rust port (DECISIONS §429): the cases.

bdbuild_cases: build.py's Blu-ray side (build_bluray, build_avchd,
build_bluray_iso, transcode and encode_status of a Blu-ray project, inspect
with link effects drawn on the HD frame) and split-disc on its own
inspection, on the worlds of step 8f (tests/rust_parity_cases8f.py) with a
short Blu-ray stream ffmpeg makes standing for what the encoders write. The
navigation, write_bdmv, the IG stream-type patch, the ROM files, AVCHD's
layout and the image writer run on both sides; what draws or encodes is
answered (tests/rust_parity_cli8f.py patches it, rust/src/parity8f_build.rs
answers it). Needs ffmpeg (with libx264).
"""

import os
import random
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tests import rust_parity_cases8f as c8f  # noqa: E402


def _bd_files(world):
    """world/bd: a Blu-ray stream (H.264 and AC-3 at oncemore's PIDs, BDAV
    packets), and two small files standing for the PG and IG streams."""
    bd = os.path.join(world, "bd")
    os.makedirs(bd, exist_ok=True)
    out = os.path.join(bd, "t.m2ts")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=d=1:s=1920x1080:r=30000/1001", "-f", "lavfi", "-i", "sine=d=1",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "15", "-bf", "0",
                        "-flags:v", "+bitexact", "-fflags", "+bitexact",
                        "-c:a", "ac3", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                        "-streamid", "0:4113", "-streamid", "1:4352", "-shortest",
                        "-f", "mpegts", "-mpegts_m2ts_mode", "1", "-mpegts_pmt_start_pid", "256", out],
                       capture_output=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg t.m2ts: {r.stderr.decode()[-500:]}")
    with open(os.path.join(bd, "sub.sup"), "wb") as f:
        f.write(b"PG" + bytes(range(64)))
    with open(os.path.join(bd, "pop.sup"), "wb") as f:
        f.write(b"PG" + bytes(range(64, 160)))
    return {k: os.path.join(bd, k) for k in ("t.m2ts", "sub.sup", "pop.sup")}


def _bd_defaults(world, run, probes, bd):
    m2ts = bd["t.m2ts"]
    return {
        "bluray.hardware_for": {"ok": False},
        "bluray.encode_title": {"files": [["{arg:out}", m2ts]]},
        "bluray.check_hardware_output": {"ok": 4},
        "bluray.picture_count": {"ok": 30},
        "bluray.encode_transition": {"files": [["{arg:out}", m2ts]]},
        "bluray.encode_black": {"files": [["{arg:out}", m2ts]]},
        "bluray.plan": {"ok": {"max_bps": 20000000, "estimated_bytes": 123456789, "capacity": 25025314816,
                               "total_seconds": 10.0, "warnings": ["bd plan note"]}},
        "bdmenu.encode_menu": {"files": [["{arg:work}/menus/{arg:menu}.m2ts", m2ts]],
                               "ok": {"m2ts": "{arg:work}/menus/{arg:menu}.m2ts", "still": True,
                                      "still_time": None, "loop_point": None, "audio": False}},
        "bdmenu.popup_stream": {"files": [["{arg:work}/{arg:menu}.popup.sup", bd["pop.sup"]]],
                                "ok": "{arg:work}/{arg:menu}.popup.sup"},
        "build.bluray_subtitles": {"files": [["{arg:work}/subs/{arg:title}/track0.sup", bd["sub.sup"]]],
                                   "ok": ["{arg:work}/subs/{arg:title}/track0.sup"]},
        "linkfx.render": {"files": [["{arg:out}", os.path.join(world, "media", "b.mp4")]]},
        # (a file no case names, a link effect's video: probed as b.mp4)
        "encode.probe": {"ok": probes["b.mp4"]},
    }


GOOD = ["mpg", "mp4", "mkv51", "sound", "clips", "copy", "lpcm", "mpg", "mp4"]


def _bd_project(rng, run, n_titles=None, menus=None, good=False, avchd=False):
    if good:
        n = n_titles or rng.randint(1, 2)
        titles = [c8f._title(rng, run, k + 1, kind=rng.choice(GOOD)) for k in range(n)]
        data = c8f._project(rng, run, n_titles=n, menus=menus)
        data["titles"] = titles
        if data.get("menus"):
            data["menus"][0]["buttons"] = [{"id": f"b{k}", "label": t["id"], "x": 100, "y": 100 + 60 * k,
                                            "action": f"title:{t['id']}"} for k, t in enumerate(titles)]
            data["menus"][0].pop("background_video", None)
        if data.get("playlists"):
            data["playlists"][0]["items"] = [t["id"] for t in titles]
    else:
        data = c8f._project(rng, run, n_titles=n_titles, menus=menus)
    data["disc"]["format"] = "bluray"
    if rng.random() < 0.6:
        bd = {}
        if rng.random() < 0.5:
            bd["target"] = rng.choice(["BD25", "BD50"])
        if rng.random() < 0.3:
            bd["video"] = rng.choice(["1080", "720"])
        if rng.random() < 0.3:
            bd["quality"] = rng.choice([19, 23, 16])
        if rng.random() < 0.25:
            bd["hardware_encoder"] = True
        data["disc"]["bluray"] = bd
    side = random.Random(repr((run, data["titles"])))     # (chances of its own: the cases that were there stay as they are)
    if side.random() < 0.5:
        data["disc"].setdefault("bluray", {})["end_black"] = side.choice([0, 0, 1, 12])
    if avchd:
        data["disc"].pop("rom_files", None) if rng.random() < 0.5 else None
    if data.get("menus"):
        main = data["menus"][0]
        r = rng.random()
        if r < 0.35:
            # the Menu key: the menu as each title's pop-up menu
            for t in data["titles"]:
                if rng.random() < 0.7:
                    t["remote_menu"] = "main"
            if rng.random() < 0.3:
                main["popup_shows"] = "all"
        if rng.random() < 0.3 and main["buttons"]:
            main["buttons"][0]["transition"] = os.path.join(run, "media", rng.choice(["b.mp4", "a.mpg"]))
        if rng.random() < 0.25 and main["buttons"]:
            main["buttons"][-1]["transition_effect"] = rng.choice(["crossfade", "fadeblack", "wipeleft"])
        if rng.random() < 0.2:
            main["buttons"].append({"id": "pic", "image": os.path.join(run, "media", "p.png"), "x": 400, "y": 300,
                                    "action": "title:t1"})
    return data


def bdbuild_cases(rng, folder):
    world, probes, vts = c8f.make_world(folder)
    bd = _bd_files(world)
    out = []
    n = [0]

    def run():
        n[0] += 1
        return os.path.join(folder, "run", str(n[0]))

    def add(data, ops, defaults=None, **kw):
        r = run()
        if callable(data):
            data = data(r)
        if callable(ops):
            ops = ops(r)
        d = _bd_defaults(world, r, probes, bd)
        d.update(defaults or {})
        case = c8f._case(world, r, probes, vts, data, ops, defaults=d, **kw)
        case["fn"] = "bdbuild.run"
        out.append(case)

    # the check: link effects drawn on the HD frame (bdmenu.hd_project)
    for _ in range(30):
        add(lambda r: _bd_project(rng, r, menus=True),
            [{"op": "inspect", "bd": True, **({"avchd": True} if rng.random() < 0.2 else {})}])
    # the Blu-ray build: a folder, again from the cache, the work kept, fast
    for _ in range(45):
        def ops(r, fast=rng.random() < 0.3, keep=rng.random() < 0.3, again=rng.random() < 0.4,
                cache=rng.random() < 0.85):
            o = {"op": "build_bluray", "out_dir": os.path.join(r, "out"), "fast": fast, "keep_work": keep,
                 "cache": cache}
            return [o] + ([o] if again else [])
        add(lambda r: _bd_project(rng, r, good=rng.random() < 0.8), ops)
    # an AVCHD card
    for _ in range(12):
        add(lambda r: _bd_project(rng, r, good=rng.random() < 0.85, avchd=True),
            lambda r, keep=rng.random() < 0.3: [{"op": "build_avchd", "out_dir": os.path.join(r, "card"),
                                                 "keep_work": keep, "fast": True}])
    # the image
    for _ in range(12):
        add(lambda r: _bd_project(rng, r, n_titles=1, good=True, menus=rng.random() < 0.5),
            lambda r, keep=rng.random() < 0.3: [{"op": "build_bluray_iso", "out_iso": os.path.join(r, "out", "bd.iso"),
                                                 "keep_work": keep, "fast": True}])
    # the hardware encoder: its slices read back
    for slices in (4, 2, None):
        add(lambda r: _bd_project(rng, r, n_titles=1, good=True, menus=False),
            lambda r: [{"op": "build_bluray", "out_dir": os.path.join(r, "out")}],
            defaults={"bluray.hardware_for": {"ok": True}, "bluray.check_hardware_output": {"ok": slices}})
    # a picture that turns out not to be copied: encoded, on the hardware too (§478)
    for hw in (False, True):
        for _ in range(3):
            add(lambda r: _bd_project(rng, r, n_titles=2, good=True, menus=False),
                lambda r: [{"op": "build_bluray", "out_dir": os.path.join(r, "out")}],
                defaults={"bluray.hardware_for": {"ok": hw}},
                answers={"bluray.encode_title": [{"raise": ["CannotCopy", "slice groups", {}]}]})
    # refused and stopped: an encoder's failure with its log, a stop, a stream too big, no space
    for cls in ("Cancelled", "KeyboardInterrupt", "ToolFailedError"):
        add(lambda r: _bd_project(rng, r, n_titles=1, good=True, menus=False),
            lambda r: [{"op": "build_bluray", "out_dir": os.path.join(r, "out")}],
            answers={"bluray.encode_title": [{
                "files": [["{arg:out}.log", os.path.join(world, "media", "log.txt")]],
                "raise": [cls, "encoding stopped", {"details": {"log": "{arg:out}.log"}}]}]})
    add(lambda r: _bd_project(rng, r, n_titles=1, good=True, menus=False),
        lambda r: [{"op": "build_bluray_iso", "out_iso": os.path.join(r, "out", "bd.iso")}],
        answers={"bluray.encode_title": [{"raise": ["ToolFailedError", "x264 said no", {}]}]})
    add(lambda r: _bd_project(rng, r, n_titles=1, good=True, menus=False),
        lambda r: [{"op": "build_bluray", "out_dir": os.path.join(r, "out")}], env={"free": 1000})
    add(lambda r: _bd_project(rng, r, n_titles=1, good=True, menus=True),
        lambda r: [{"op": "build_bluray", "out_dir": os.path.join(r, "out")}],
        answers={"bdmenu.encode_menu": [{"raise": ["OncemoreError", "the menu could not be drawn", {"code": "x"}]}]})
    # a title that ends before its time; the black after it that ffmpeg did not make (chances of their own)
    side = random.Random("a title cut short")
    for name, op, wrong in (("encode.check_end", "build_bluray", ["OncemoreError", "the end is missing", {"code": "title_cut_short"}]),
                            ("encode.check_end", "transcode", ["OncemoreError", "the end is missing", {"code": "source_cut_off"}]),
                            ("bluray.encode_black", "build_bluray", ["ToolFailedError", "x264 said no", {}])):
        add(lambda r: {**_bd_project(side, r, n_titles=1, good=True, menus=False), "playlists": []},
            lambda r, op=op: [{"op": op, **({"out_dir": os.path.join(r, "out")} if op == "build_bluray" else {"title_ids": None})}],
            answers={name: [{"raise": wrong}]})
    add(lambda r: _bd_project(rng, r, n_titles=1, good=True, menus=False),
        lambda r: [{"op": "build_bluray", "out_dir": os.path.join(r, "out")}],
        answers={"bluray.encode_title": [{"files": [["{arg:out}", os.path.join(world, "media", "log.txt")]]}]})
    # Transcode now and the status of a Blu-ray project
    for _ in range(14):
        def ops(r, ids=rng.choice([None, ["t1"], ["t1", "t9"], ["t2"]])):
            return [{"op": "encode_status"}, {"op": "transcode", "title_ids": ids}, {"op": "encode_status"},
                    {"op": "transcode", "title_ids": ids}]
        add(lambda r: _bd_project(rng, r, n_titles=2, good=rng.random() < 0.8, menus=rng.random() < 0.5), ops)
    # split-disc on its own inspection
    for _ in range(30):
        def ops(r, force=rng.random() < 0.75, into=rng.random() < 0.6, data=None):
            return [{"op": "split", "path": os.path.join(r, "p", "project.oncemore.json"), "data": data,
                     "into": os.path.join(r, "halves") if into else None, "force": force,
                     "v313": sys.version_info >= (3, 13)}]

        def data_and_ops(r):
            d = c8f._project(rng, r, n_titles=rng.randint(1, 4))
            if rng.random() < 0.15:
                d["disc"]["format"] = "bluray"
            return d

        r_data = {}

        def data(r, r_data=r_data):
            r_data["d"] = data_and_ops(r)
            return r_data["d"]

        add(data, lambda r, r_data=r_data, f=ops: f(r, data=r_data["d"]))
    return out


def cases(rng, folder=None):
    if folder is None:
        import atexit
        import tempfile
        folder = tempfile.mkdtemp(prefix="oncemore-9b-")
        atexit.register(shutil.rmtree, folder, True)
    return bdbuild_cases(rng, folder)
