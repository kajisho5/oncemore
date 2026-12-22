"""Python against Rust, the same work: each command as a program, and the app's own server.
Nothing else may run meanwhile. Medians; writes ops.json."""
import json, os, re, shutil, statistics, subprocess, sys, tempfile, time, urllib.request

ROOT = "/home/user/oncemore-r11"
HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, "recital")
BIN = os.path.join(ROOT, "rust/target/release/oncemore-core")
STATIC = os.path.join(ROOT, "oncemore/gui/static")
ENV = dict(os.environ, ONCEMORE_GUI_STATIC=STATIC, PYTHONPATH=ROOT, XDG_CONFIG_HOME=tempfile.mkdtemp())
ENGINES = {"python": [sys.executable, "-m", "oncemore"], "rust": [BIN, "cli"]}
GUI = {"python": [sys.executable, "-m", "oncemore", "gui"], "rust": [BIN, "gui"]}
TMP = tempfile.mkdtemp()
out = {"cli": {}, "app": {}}


def run(cmd, **k):
    t = time.perf_counter()
    r = subprocess.run(cmd, capture_output=True, env=ENV, cwd=TMP, **k)
    return time.perf_counter() - t, r


chap = os.path.join(TMP, "c.txt")
COMMANDS = {
    "start": ["--version"],
    "check the project": ["validate", P, "--no-media"],
    "check the project and its media": ["validate", P],
    "press the remote's keys": ["simulate", P, "down", "down", "enter", "down", "enter"],
    "write a chapter file": ["export-chapters", P, "show", "-o", chap],
    "the contract": ["contract"],
    "what the cache holds": ["cache", P],
}
for name, args in COMMANDS.items():
    row, texts = {}, {}
    for e, cmd in ENGINES.items():
        t, r = run(cmd + args)
        texts[e] = (r.returncode, r.stdout)
        ts = [run(cmd + args)[0] for _ in range(15)]
        row[e] = statistics.median(ts)
    row["same"] = texts["python"] == texts["rust"]
    row["code"] = texts["python"][0]
    row["ratio"] = row["python"] / row["rust"]
    out["cli"][name] = row
    print(f"{name:34}{row['python']*1000:9.1f} ms{row['rust']*1000:9.1f} ms{row['ratio']:7.1f}x  same={row['same']} code={row['code']}")
    if not row["same"]:
        print("   py:", texts["python"][1][-160:], "\n   rs:", texts["rust"][1][-160:])


def rss(pid):
    s = open(f"/proc/{pid}/status").read()
    return int(re.search(r"VmRSS:\s+(\d+)", s)[1]) / 1024, int(re.search(r"VmHWM:\s+(\d+)", s)[1]) / 1024


class App:
    def __init__(self, e):
        t = time.perf_counter()
        self.p = subprocess.Popen(GUI[e] + [P, "--no-browser"], env=ENV, cwd=TMP, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for line in self.p.stderr:
            m = re.search(rb"http://127\.0\.0\.1:(\d+)/#token=(\S+)", line)
            if m:
                break
        self.base, self.token = f"http://127.0.0.1:{int(m[1])}", m[2].decode()
        self.get("/")
        self.ready = time.perf_counter() - t

    def get(self, path, body=None):
        r = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                   headers={"X-Oncemore-Token": self.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=60) as x:
            return x.read()


project = json.load(open(P + "/project.oncemore.json"))
ops = {
    "open the project": ("/api/state", None),
    "check an edit": ("/api/check", {"project": project}),
    "draw the flowchart": ("/api/graph", {"project": project}),
}
res = {}
for e in GUI:
    starts = []
    for _ in range(9):
        a = App(e); starts.append(a.ready); a.p.kill(); a.p.wait()
    a = App(e)
    time.sleep(.5)
    m0 = rss(a.p.pid)
    row = {"start": statistics.median(starts), "rss_start": m0[0]}
    for name, (path, body) in ops.items():
        try:
            a.get(path, body)
            ts = []
            for _ in range(40):
                t = time.perf_counter(); a.get(path, body); ts.append(time.perf_counter() - t)
            row[name] = statistics.median(ts)
        except Exception as x:
            row[name] = None; print(e, name, x, getattr(x, "read", lambda: b"")()[:200])
    row["rss_after"], row["rss_most"] = rss(a.p.pid)
    a.p.kill(); a.p.wait()
    res[e] = row
out["app"] = res
for k in res["python"]:
    p, r = res["python"][k], res["rust"][k]
    if p and r:
        print(f"app: {k:30}{p:10.4f}{r:10.4f}{p/r:8.1f}x")
json.dump(out, open(os.path.join(HERE, "ops.json"), "w"), indent=1)
shutil.rmtree(TMP)
