"""Python against Rust, part by part, on one machine: the table of docs/measurements/speed.md.

    python rust/tools/speed.py [--markdown FILE] [--json FILE] [--only parts,commands,streams,app] [part ...]

Nothing else should run meanwhile. Each number is the shortest of several runs, Python and Rust in turn, so that a
busy moment of the machine meets both.

* A part: all its parity cases (tests/rust_parity_cases.py), whose answers are the same byte for byte (the engine as
  1.6 has it, as in the parity tests: `ONCEMORE_AS_1_6`), done by one program. Its start is not counted (Python's includes importing oncemore); the cases are done as many times over as it
  takes for the time to be more than the clock's noise.
* A command: typed in a terminal, from the return key to the prompt, its start included.
* A stream: the sound and the flags of an hour of video, as `bench.py --lpcm` and `--pulldown` do it.
* The app: from its start to the page's first answer, one check after an edit, and the memory of its server.

What ffmpeg does is in none of them: it is the same program for both.
"""

import argparse
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bench  # noqa: E402
from bench import BIN, ROOT, rust_parity_cases  # noqa: E402

PY = [sys.executable, os.path.join(ROOT, "tests", "rust_parity_cli.py")]

# part: (its name, the module of the parity tests, the one function of it or None for all)
PARTS = [
    ("Project files", "project", None), ("Project packing", "projectfile", None), ("New projects", "scaffold", None),
    ("Project templates", "projecttemplates", None), ("Settings", "settings", None), ("Requests", "request", None),
    ("Command texts", "navigation", None), ("Menu scripts", "navscript", None), ("DVD authoring", "author", None),
    ("DVD folders", "videots", None), ("Disc simulator", "simulate", None), ("Flowchart", "graph", None),
    ("Menu rendering", "menu", None), ("Menu templates", "templates", None), ("Menu conversion", "convertmenu", None),
    ("Photoshop files", "psd", None), ("Photoshop menus", "psdmenu", None), ("Font check", "fontcheck", None),
    ("Font faces", "fontfaces", None), ("Buttons on video", "titlebuttons", None), ("Transitions", "linkfx", None),
    ("Blu-ray planning", "bluray", None), ("Blu-ray menus", "bdmenu", None), ("Pop-up menus", "libs", "libs.bdmvkit.ig"),
    ("Subtitle pictures", "libs", "libs.vtskit.unit"), ("Blu-ray subtitles", "libs", "libs.bdmvkit.pgs"),
    ("DVD commands", "libs", "libs.vtskit.lang"), ("AVCHD", "avchd", None),
    ("Disc space", "space", None), ("Disc splitting", "splitdisc", None), ("Disc images", "discimage", None),
    ("Image writing", "isomake", None), ("Layer break", "layerbreak", None), ("Test discs", "testdisc", None),
    ("Encode planning", "encode", None), ("Encode presets", "encodepresets", None), ("Presets", "presets", None),
    ("Preset library", "presetlib", None), ("Pulldown", "pulldown", None), ("Clips", "clips", None),
    ("Slideshows", "slideshow", None), ("Scene detection", "scenes", None), ("Chapters from silence", "silencechapters", None),
    ("Chapter files", "chapterfile", None), ("Name lists", "namelist", None), ("Subtitle files", "captions", None),
    ("Reports", "report", None), ("Printables", "printables", None), ("Web export", "web", None), ("Clipboard", "clipboard", None),
    ("Build queue", "buildqueue", None), ("Burning", "burn", None), ("Update check", "update", None), ("PNG", "png4", None),
    ("XML", "xml", None),
]


def seconds(cmd, **more):
    t = time.perf_counter()
    subprocess.run(cmd, check=True, capture_output=True, cwd=ROOT, **more)
    return time.perf_counter() - t


def both(python, rust, runs=3, **more):
    """The shortest time of each, one after the other."""
    times = [(seconds(python, **more), seconds(rust, **more)) for _ in range(runs)]
    return min(t[0] for t in times), min(t[1] for t in times)


def parts(only, tmp, say):
    path = os.path.join(tmp, "cases.json")

    def run(cases, runs=3):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cases, f)
        return both(PY + [path], [BIN, "parity", path], runs, env={**os.environ, "ONCEMORE_AS_1_6": "1"})

    start = run([], 7)
    say(f"{'the start of the program':<26}{'':>8}{start[0]:>10.4f}{start[1]:>9.4f}")
    rows, known = [], {}
    for name, module, function in PARTS:
        if only and name.lower() not in only and module not in only:
            continue
        if module not in known:
            known[module] = rust_parity_cases.cases(module)
        cases = [c for c in known[module] if function in (None, c["fn"])]
        p, r = (max(t - s, 1e-4) for t, s in zip(run(cases), start))
        times = max(1, min(math.ceil(0.25 / r), math.floor(5 / p), 400))
        if times > 1:
            p, r = (max(t - s, 1e-4) / times for t, s in zip(run(cases * times), start))
        rows.append({"part": name, "cases": len(cases), "times": times, "python": p, "rust": r, "ratio": p / r})
        say(f"{name:<26}{len(cases):>8}{p:>10.4f}{r:>9.4f}{p / r:>8.1f}  (x{times})")
    return {"start": {"python": start[0], "rust": start[1]}, "rows": rows}


def recital(folder, minutes=30):
    """A disc as people make them: a show of 40 named chapters with a chapter menu, two short titles, a menu to set
    the subtitles. (Its video is ffmpeg's test picture: nothing here looks at it.)"""
    os.makedirs(os.path.join(folder, "media"))
    for name, length in (("show.mp4", minutes * 60), ("making.mp4", 60), ("bonus.mp4", 30)):
        subprocess.run([shutil.which("ffmpeg"), "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"testsrc2=size=320x180:rate=30000/1001:duration={length}", "-f", "lavfi", "-i",
                        f"sine=frequency=440:sample_rate=48000:duration={length}", "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", os.path.join(folder, "media", name)], check=True)

    def stamp(x):
        return f"{int(x // 3600):02d}:{int(x // 60 % 60):02d}:{x % 60:06.3f}"
    with open(os.path.join(folder, "media", "show.srt"), "w", encoding="utf-8") as f:
        f.writelines(f"{k + 1}\n{stamp(k * 5 + 1)} --> {stamp(k * 5 + 4)}\nLine {k + 1}\n\n".replace(".", ",")
                     for k in range(minutes * 12))
    sound = {"codec": "ac3", "bitrate": "192k"}
    step = minutes * 60 / 40
    project = {
        "version": 1,
        "disc": {"label": "RECITAL", "standard": "NTSC", "aspect": "16:9", "target": "DVD5", "first_play": "menu:main"},
        "titles": [
            {"id": "show", "name": "The show", "source": "media/show.mp4", "audio": sound, "end_action": "menu:main",
             "chapters": [{"time": stamp(k * step), "name": f"{k + 1}. Player {k + 1}"} for k in range(40)],
             "subtitles": [{"file": "media/show.srt", "lang": "en"}], "auto_chapter_menu": {"id": "chapters", "back": "menu:main"}},
            {"id": "making", "name": "The making", "source": "media/making.mp4", "chapters": [0, 20, 40], "audio": sound,
             "end_action": "menu:main"},
            {"id": "bonus", "name": "Bonus", "source": "media/bonus.mp4", "chapters": [0], "audio": sound,
             "end_action": "menu:main"}],
        "menus": [
            {"id": "main", "background_color": "#101014", "texts": [{"text": "RECITAL", "x": 100, "y": 70, "size": 52}],
             "buttons": [{"id": i, "label": label, "x": 100, "y": 180 + 50 * n, "action": action} for n, (i, label, action) in enumerate([
                 ("all", "PLAY ALL", "playall"), ("ch", "CHAPTERS", "menu:chapters"), ("mk", "THE MAKING", "title:making"),
                 ("bn", "BONUS", "title:bonus"), ("st", "SET UP", "menu:setup")])]},
            {"id": "setup", "background_color": "#101014", "texts": [{"text": "SET UP", "x": 100, "y": 70, "size": 44}],
             "buttons": [{"id": i, "label": label, "x": 100, "y": 200 + 60 * n, "action": action} for n, (i, label, action) in enumerate([
                 ("on", "SUBTITLES ON", "subtitle:1"), ("off", "SUBTITLES OFF", "subtitle:off"), ("back", "BACK", "menu:main")])]}]}
    with open(os.path.join(folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
        json.dump(project, f, indent=1)
    return folder


def surroundings(tmp):
    return dict(os.environ, PYTHONPATH=ROOT, HOME=os.path.join(tmp, "home"), ONCEMORE_CONFIG=os.path.join(tmp, "config"),
                ONCEMORE_CACHE=os.path.join(tmp, "cache"), ONCEMORE_UPDATE_AT_START="0",
                ONCEMORE_GUI_STATIC=os.path.join(ROOT, "oncemore", "gui", "static"))


def commands(show, tmp, say):
    env, rows = surroundings(tmp), []
    for name, args in (("Start", ["--version"]), ("Check a project", ["validate", show, "--no-media"]),
                       ("Check it and its media", ["validate", show]),
                       ("Press the remote's keys", ["simulate", show, "--keys", "down,down,enter,down,enter"]),
                       ("Write a chapter file", ["export-chapters", show, "--title", "show", "-o", os.path.join(tmp, "c.txt")])):
        cmds = [sys.executable, "-m", "oncemore", *args], [BIN, "cli", *args]
        said = [subprocess.run(c, capture_output=True, env=env, cwd=ROOT) for c in cmds]
        if said[0].returncode or said[0].stdout != said[1].stdout:
            raise SystemExit(f"{name}: the implementations differ\n{said}")
        p, r = both(*cmds, runs=15, env=env)
        rows.append({"command": name, "python": p, "rust": r, "ratio": p / r})
        say(f"{name:<34}{p * 1000:>10.1f} ms{r * 1000:>8.1f} ms{p / r:>8.1f}")
    return rows


class App:
    """The app's server on the project, as the Mac app starts it."""

    def __init__(self, cmd, env):
        t = time.perf_counter()
        self.p = subprocess.Popen(cmd, env=env, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for line in self.p.stderr:
            m = re.search(rb"http://127\.0\.0\.1:(\d+)/#token=(\S+)", line)
            if m:
                break
        self.base, self.token = f"http://127.0.0.1:{int(m[1])}", m[2].decode()
        self.ask("/")
        self.ready = time.perf_counter() - t

    def ask(self, path, body=None):
        q = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                   headers={"X-Oncemore-Token": self.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(q, timeout=120) as a:
            return a.read()

    def memory(self):
        """What the server keeps in memory, in MB (Linux; None elsewhere)."""
        try:
            with open(f"/proc/{self.p.pid}/status") as f:
                return int(re.search(r"VmRSS:\s+(\d+)", f.read())[1]) / 1024
        except OSError:
            return None

    def end(self):
        self.p.kill()
        self.p.wait()
        self.p.stderr.close()


def app(show, tmp, say):
    env, got = surroundings(tmp), {}
    with open(os.path.join(show, "project.oncemore.json"), encoding="utf-8") as f:
        project = json.load(f)
    for engine, cmd in (("python", [sys.executable, "-m", "oncemore", "gui"]), ("rust", [BIN, "gui"])):
        starts = []
        for _ in range(9):
            a = App(cmd + [show, "--no-browser"], env)
            starts.append(a.ready)
            a.end()
        a = App(cmd + [show, "--no-browser"], env)
        a.ask("/api/state")
        row = {"start": min(starts), "memory": a.memory()}
        for name, path in (("check after an edit", "/api/validate"), ("draw the flowchart", "/api/graph")):
            times = []
            for n in range(25):
                project["disc"]["label"] = f"RECITAL_{n}"          # (an edit: nothing is answered from before)
                t = time.perf_counter()
                a.ask(path, {"project": project})
                times.append(time.perf_counter() - t)
            row[name] = statistics.median(times)
        row["memory after"] = a.memory()
        a.end()
        got[engine] = row
    for name in got["python"]:
        p, r = got["python"][name], got["rust"][name]
        if p and r:
            say(f"{'app: ' + name:<34}{p:>10.4f}{r:>10.4f}{p / r:>8.1f}")
    return got


def table(out):
    """The page docs/measurements/speed.md."""
    m = out["machine"]
    rows = sorted(out["parts"]["rows"], key=lambda r: -r["ratio"]) if out.get("parts") else []
    text = ["# Python against Rust", "",
            f"Made by `python rust/tools/speed.py` with oncemore {m['version']}, Python {m['python']}, on {m['cpu']} "
            f"({m['cores']} cores, {m['system']}). How each number is taken is said at the top of that file. Both do the same "
            "work: the parity tests compare the answers byte for byte. ffmpeg's encoding, most of a build's time, is the same "
            "program for both and is in no number here."]
    if out.get("commands"):
        text += ["", "## Commands", "", "| Command | Python | Rust | Times faster |", "|---|---|---|---|"]
        text += [f"| {r['command']} | {r['python'] * 1000:.0f} ms | {r['rust'] * 1000:.1f} ms | {r['ratio']:.0f} |" for r in out["commands"]]
    if out.get("app"):
        a, b = out["app"]["python"], out["app"]["rust"]
        text += ["", "## The app's server", "", "| | Python | Rust | Times |", "|---|---|---|---|"]
        for name, what in (("start", "Start, to the page's first answer"), ("check after an edit", "Check after an edit"),
                           ("draw the flowchart", "The flowchart's boxes and lines")):
            text.append(f"| {what} | {a[name] * 1000:.0f} ms | {b[name] * 1000:.1f} ms | {a[name] / b[name]:.1f} |")
        if a["memory"] and b["memory"]:
            text.append(f"| Memory with a project open | {a['memory']:.1f} MB | {b['memory']:.1f} MB | {a['memory'] / b['memory']:.1f} |")
    if out.get("streams"):
        text += ["", "## An hour of video", "", "| Stream | Python | Rust | Times faster |", "|---|---|---|---|"]
        text += [f"| {r['stream']} | {r['python']:.2f} s | {r['rust']:.2f} s | {r['ratio']:.1f} |" for r in out["streams"]]
    if rows:
        s = out["parts"]["start"]
        text += ["", "## Part by part", "",
                 f"Without the start of the program (Python {s['python'] * 1000:.0f} ms, Rust {s['rust'] * 1000:.1f} ms).", "",
                 "| Part | Cases | Python | Rust | Times faster |", "|---|---|---|---|---|"]
        text += [f"| {r['part']} | {r['cases']:,} | {r['python'] * 1000:,.1f} ms | {r['rust'] * 1000:,.2f} ms | {r['ratio']:.1f} |" for r in rows]
    return "\n".join(text) + "\n"


def streams(minutes, say):
    """bench.py's two tables, read back."""
    rows = []
    for option in ("--lpcm", "--pulldown"):
        r = subprocess.run([sys.executable, bench.__file__, option, str(minutes)], check=True, capture_output=True, text=True, cwd=ROOT)
        say(r.stdout.rstrip())
        for line in r.stdout.splitlines()[1:]:
            m = re.fullmatch(r"(.+?)\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", line)
            rows.append({"stream": m[1], "mb": int(m[2]), "python": float(m[4]), "rust": float(m[5]),
                         "ratio": float(m[4]) / float(m[5])})
    return rows


def machine():
    cpu = platform.processor() or platform.machine()
    try:
        with open("/proc/cpuinfo") as f:
            cpu = re.search(r"model name\s*:\s*(.+)", f.read())[1]
    except (OSError, TypeError):
        pass
    from oncemore import __version__
    return {"cpu": cpu, "cores": os.cpu_count(), "system": f"{platform.system()} {platform.machine()}",
            "python": platform.python_version(), "version": __version__}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--markdown")
    ap.add_argument("--json")
    ap.add_argument("--only", default="parts,commands,streams,app")
    ap.add_argument("--minutes", type=int, default=60, help="how long the streams are")
    ap.add_argument("part", nargs="*")
    a = ap.parse_args(argv)
    subprocess.run(["cargo", "build", "--release", "--quiet", "--manifest-path", os.path.join(ROOT, "rust", "Cargo.toml")], check=True)

    def say(line):
        print(line, flush=True)
    out, want = {"machine": machine()}, a.only.split(",")
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "home"))
        if "parts" in want:
            out["parts"] = parts([p.lower() for p in a.part], tmp, say)
        if "commands" in want or "app" in want:
            show = recital(os.path.join(tmp, "Recital"))
            if "commands" in want:
                out["commands"] = commands(show, tmp, say)
            if "app" in want:
                out["app"] = app(show, tmp, say)
    if "streams" in want:
        out["streams"] = streams(a.minutes, say)
    for path, text in ((a.json, json.dumps(out, indent=1)), (a.markdown, table(out))):
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
    if not (a.json or a.markdown):
        print(table(out))


if __name__ == "__main__":
    main()
