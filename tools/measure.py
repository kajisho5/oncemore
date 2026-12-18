#!/usr/bin/env python3
"""Where a build's time goes: each layer of oncemore's own Python, and
ffmpeg (DECISIONS §387).

    python tools/measure.py <project> -o disc.iso [--format dvd|bluray] [--fast] [--json out.json]

The build is `oncemore iso <project> -o disc.iso --no-cache` run in this
process, with a new encode cache and settings folder. While it runs, a
thread looks at every thread's stack every few milliseconds
(sys._current_frames) and puts the time since its last look on the layer
the stack is in, the innermost frame deciding:

    vtskit, udfkit, dvdcc         oncemore/_vendor/<library>
    bdmvkit m2ts                  oncemore/_vendor/bdmvkit/m2ts.py (scanning the streams)
    bdmvkit                       the rest of bdmvkit (clips, playlists, menus)
    lpcmfix, png4                 oncemore/lpcmfix.py, oncemore/png4.py
    oncemore (other)              the rest of oncemore (planning, copying, hashing ...)
    waiting for a program         subprocess, or tools.run waiting for its program
    idle                          a thread waiting for another (threading, queue)

ffmpeg and ffprobe are run through the harness's wrapper (tools/golden.py)
in its timed form, which writes each command's start, end and CPU time.

The report gives, for each layer, its thread-seconds (summed over threads)
and its wall seconds (the time at least one thread was in it), and the
build's wall time split into: Python working and no program running,
a program running and Python not working, both, and neither.
"""

import argparse
import json
import os
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import golden  # noqa: E402

PKG = os.path.join(ROOT, "oncemore") + os.sep
VENDOR = os.path.join(PKG, "_vendor") + os.sep
COMPUTE = ("vtskit", "udfkit", "dvdcc", "bdmvkit m2ts", "bdmvkit", "lpcmfix", "png4",
           "oncemore (other)", "other Python")
WAITS = {"_wait", "_communicate", "_stream", "_pieces", "run", "popen", "finished"}


def layer_of(frame):
    """The layer of a stack, from its innermost frame outwards."""
    f = frame
    while f is not None:
        path = f.f_code.co_filename
        base = os.path.basename(path)
        if base in ("subprocess.py", "selectors.py"):
            return "waiting for a program"
        if base in ("threading.py", "queue.py") or (os.sep + "concurrent" + os.sep) in path:
            return "idle"
        if path.startswith(VENDOR):
            lib = path[len(VENDOR):].split(os.sep)[0]
            if lib == "bdmvkit" and base == "m2ts.py":
                return "bdmvkit m2ts"
            return lib
        if path.startswith(PKG):
            if base == "tools.py" and f.f_code.co_name in WAITS:
                return "waiting for a program"
            if base == "lpcmfix.py":
                return "lpcmfix"
            if base == "png4.py":
                return "png4"
            return "oncemore (other)"
        f = f.f_back
    return "other Python"


def _cpu_clock(tid):
    """(the CPU-time clock of a thread, its reading now), or (None, None)
    where the system has none."""
    try:
        clk = time.pthread_getcpuclockid(tid)
        return clk, time.clock_gettime(clk)
    except (AttributeError, OSError):
        return None, None


class Sampler(threading.Thread):
    """Every `interval` seconds: each thread's layer and the CPU time it used
    since the last look (its own CPU clock, where the system has one; on
    other systems the time since the last look is used)."""

    def __init__(self, interval):
        super().__init__(daemon=True)
        self.interval = interval
        self.stop = threading.Event()
        self.cpu = {}               # layer -> CPU seconds
        self.wall = {}              # layer -> wall seconds with a thread in it
        self.ticks = []             # (wall time, seconds, Python CPU seconds in them)
        self.per_thread_cpu = None
        self.own_cpu = 0.0

    def run(self):
        me = threading.get_ident()
        last = time.perf_counter()
        seen = {}                   # tid -> (clock, last CPU reading)
        while not self.stop.wait(self.interval):
            now = time.perf_counter()
            dt, last = now - last, now
            layers, busy = set(), 0.0
            for tid, frame in sys._current_frames().items():
                if tid == me:
                    continue
                name = layer_of(frame)
                if tid not in seen:
                    seen[tid] = _cpu_clock(tid)
                clk, before = seen[tid]
                if clk is not None:
                    try:
                        t = time.clock_gettime(clk)
                    except OSError:         # the thread has ended
                        continue
                    used = t - before
                    seen[tid] = (clk, t)
                    self.per_thread_cpu = True
                else:
                    used = dt if name in COMPUTE else 0.0
                    self.per_thread_cpu = False
                if used > 0:
                    self.cpu[name] = self.cpu.get(name, 0.0) + used
                    busy += used
                layers.add(name)
            for name in layers:
                self.wall[name] = self.wall.get(name, 0.0) + dt
            self.ticks.append((time.time(), dt, busy))
        self.own_cpu = time.thread_time()       # (what the looking itself cost)


def union(intervals):
    total, end = 0.0, None
    for a, b in sorted(intervals):
        if end is None or a > end:
            total += b - a
            end = b
        elif b > end:
            total += b - end
            end = b
    return total


def wall_split(ticks, intervals):
    """The wall time in ticks where Python was working (it used at least half
    of the tick's time on the CPU), a program was running, both, neither."""
    iv = sorted(intervals)
    out = {"python only": 0.0, "program only": 0.0, "both": 0.0, "neither": 0.0}
    k, open_ = 0, []
    for t, dt, busy in ticks:
        while k < len(iv) and iv[k][0] <= t:
            open_.append(iv[k][1])
            k += 1
        open_ = [e for e in open_ if e >= t - dt]
        py, ext = busy >= dt / 2, bool(open_)
        key = "both" if py and ext else "python only" if py else "program only" if ext else "neither"
        out[key] += dt
    return out


def measure(project, iso, fmt=None, fast=False, interval=0.005, keep=False):
    from oncemore import cli
    from oncemore import tools as otools
    work = tempfile.mkdtemp(prefix="oncemore-measure-")
    calls = os.path.join(work, "calls")
    os.makedirs(os.path.join(work, "bin"))
    env = golden.install_wrappers(os.path.join(work, "bin"), calls, timed=True)
    env["ONCEMORE_CACHE"] = os.path.join(work, "cache")
    env["ONCEMORE_CONFIG"] = os.path.join(work, "config")
    os.makedirs(env["ONCEMORE_CONFIG"])
    saved = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    otools.reset_cache()
    build_dir = os.path.join(os.path.dirname(os.path.abspath(iso)), "measure-build")
    args = ["iso", project, "-o", iso, "--no-cache", "--iso-tool", "builtin",
            "--build-dir", build_dir]
    if fmt:
        args += ["--format", fmt]
    if fast:
        args.append("--fast")
    if keep:
        args.append("--keep-work")
    sampler = Sampler(interval)
    t0 = time.time()
    cpu0 = time.process_time()
    sampler.start()
    try:
        rc = cli.main(args)
    finally:
        sampler.stop.set()
        sampler.join()
        t1 = time.time()
        cpu1 = time.process_time()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        otools.reset_cache()
    cmds = golden.read_commands(calls) if os.path.isdir(calls) else []
    shutil.rmtree(work, ignore_errors=True)
    progs = {}
    for c in cmds:
        p = progs.setdefault(c["tool"], {"calls": 0, "wall_sum": 0.0, "cpu": 0.0, "iv": []})
        p["calls"] += 1
        p["wall_sum"] += c["end"] - c["start"]
        p["cpu"] += c["user"] + c["sys"]
        p["iv"].append((c["start"], c["end"]))
    every = []
    for p in progs.values():
        every += p["iv"]
        p["wall_union"] = union(p.pop("iv"))
    split = wall_split(sampler.ticks, every)
    return {
        "exit": rc, "total": t1 - t0, "samples": len(sampler.ticks),
        "python_cpu": cpu1 - cpu0, "sampler_cpu": sampler.own_cpu, "per_thread_cpu": sampler.per_thread_cpu,
        "cpu": sampler.cpu, "wall": sampler.wall, "split": split,
        "programs_wall": union(every),
        "programs": progs,
        "iso_bytes": os.path.getsize(iso) if os.path.exists(iso) else 0,
        "build_dir": build_dir,
    }


def report(r):
    out = [f"exit {r['exit']}, {r['total']:.1f} s in all, {r['samples']} samples; "
           f"ISO {r['iso_bytes'] / 1e9:.3f} GB",
           f"oncemore's process used {r['python_cpu']:.1f} s of CPU ({r['sampler_cpu']:.1f} s of "
           f"them this measuring); programs ran "
           f"{r['programs_wall']:.1f} s of the wall time"
           + ("" if r["per_thread_cpu"] else " (no per-thread CPU clocks here: CPU = wall)"), "",
           f"{'layer':24} {'CPU s':>9} {'wall s':>9}"]
    for name in sorted(set(r["cpu"]) | set(r["wall"]), key=lambda n: -r["cpu"].get(n, 0)):
        out.append(f"{name:24} {r['cpu'].get(name, 0.0):9.2f} {r['wall'].get(name, 0.0):9.1f}")
    rest = r["python_cpu"] - r["sampler_cpu"] - sum(r["cpu"].values())
    out.append(f"{'(not put on a layer)':24} {rest:9.2f}")
    out += ["", f"{'program':10} {'calls':>6} {'wall sum':>9} {'wall union':>11} {'CPU s':>9}"]
    for name, p in sorted(r["programs"].items()):
        out.append(f"{name:10} {p['calls']:6} {p['wall_sum']:9.1f} {p['wall_union']:11.1f} {p['cpu']:9.1f}")
    out += ["", "the build's wall time:"]
    for k, v in r["split"].items():
        out.append(f"  {k:14} {v:9.1f} s  {100 * v / r['total']:5.1f}%")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("project")
    ap.add_argument("-o", "--output", required=True, help="the ISO to write")
    ap.add_argument("--format", choices=("dvd", "bluray"))
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--interval", type=float, default=0.005, help="seconds between samples")
    ap.add_argument("--keep-work", action="store_true")
    ap.add_argument("--json", help="also write the numbers to this file")
    args = ap.parse_args(argv)
    r = measure(args.project, args.output, args.format, args.fast, args.interval, args.keep_work)
    print(report(r))
    if args.json:
        with open(args.json, "w") as f:
            json.dump(r, f, indent=1)
    return 0 if r["exit"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
