"""long_parts.py <engine> <seconds> <fmt,...> [try] [reopen]: memory and starts of a long title's build, of the same build again, its try, and the disc opened again."""
import sys, os, json, re, time, tempfile, shutil, subprocess, contextlib, urllib.parse, urllib.error, threading
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import count_work as C
engine, secs, fmts, more = sys.argv[1], sys.argv[2], sys.argv[3].split(","), sys.argv[4:]
f = os.path.realpath(tempfile.mkdtemp(prefix="count-work-disc-", dir=os.path.expanduser("~"))); os.makedirs(f + "/media")
MB = lambda n: round(n / 1048576, 1)
def mem(pid):
    t = open(f"/proc/{pid}/status").read(); return [int(re.search(k + r":\s+(\d+)", t)[1]) / 1024 for k in ("VmHWM", "RssAnon")]
def size(d): return MB(sum(os.path.getsize(os.path.join(a, x)) for a, _, z in os.walk(d) for x in z))
@contextlib.contextmanager
def watch(pid):
    m = [0, 0]; end = threading.Event()
    def run():
        while not end.is_set():
            try: m[:] = [max(a, b) for a, b in zip(m, mem(pid))]
            except Exception: pass
            time.sleep(.01)
    t = threading.Thread(target=run); t.start()
    try: yield m
    finally: end.set(); t.join()
def line(name, w, m, note=""):
    r = w.row(); print(f"{name:28} ffmpeg {r['ffmpeg']:3} ffprobe {r['ffprobe']:3} other {r['other']} again {r['again']:3} | peak {m[0]:6.1f} own {m[1]:6.1f} MB {note}", flush=True)
    for n, x in w.repeated[:8]: print("       again:", n, " ".join(x)[:260])
try:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=24000/1001:duration={secs},noise=alls=20:allf=t", "-f", "lavfi", "-i", f"sine=440:duration={secs}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", f + "/media/long.mp4"], check=True, stdin=subprocess.DEVNULL)
    os.utime(f + "/media/long.mp4", (1.7e9, 1.7e9))
    json.dump({"version": 1, "disc": {"label": "L", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"}, "titles": [{"id": "t1", "source": "media/long.mp4", "chapters": [0, 5]}, ]}, open(f + "/project.oncemore.json", "w"))
    with contextlib.closing(C.Counted(engine, f)) as c:
        def cli(name, *a):
            with c.work() as w:
                p = subprocess.Popen([c.engine, "cli", *a], env=c.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                with watch(p.pid) as m: out = p.communicate()[0]
            line(name, w, m, f"rc {p.returncode}")
            if p.returncode: print(out[-900:])
        def app(name, fn):
            with c.work() as w, watch(c.proc.pid) as m: r = fn()
            line(name, w, m); return r
        def job(r):
            since = 0
            while True:
                x = c.call(f"/api/jobs/{r['job']}?since={since}"); ev = x.get("events") or []; since += len(ev)
                for e in ev:
                    if e.get("event") == "error": print("   error", str(e)[:500])
                if x.get("done"): return x
                time.sleep(.05)
        for k in fmts:
            out = f"{f}/{k}"
            cli(k + " build", "build", f, "--format", k, "-o", out, "--fast"); print("   the disc", size(out), "MB")
            cli(k + " build again", "build", f, "--format", k, "-o", out, "--fast")
            if "try" in more: cli(k + " try", "try", out); cli(k + " try with project", "try", out, "--project", f)
            if "reopen" in more:
                q = urllib.parse.urlencode({"path": out})
                try:
                    app(k + " reopen_disc", lambda: c.call("/api/reopen_disc?" + q)); t = app(k + " reopen_titles", lambda: c.call("/api/reopen_titles?" + q + "&format=" + k))
                    app(k + " import", lambda: job(c.call("/api/reopen_import", {"path": out, "titles": [{"number": x["number"]} for x in t["titles"]], "project": json.load(open(f + "/project.oncemore.json"))})))
                    app(k + " image", lambda: job(c.call("/api/reopen_disc", {"path": out})))
                except urllib.error.HTTPError as e: print("  !!", e.code, e.read()[:400])
            shutil.rmtree(out, ignore_errors=True)
finally: shutil.rmtree(f, ignore_errors=True)
