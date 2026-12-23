"""new_parts.py <engine> <what,...>: what 2.0's own things start, each asked twice, and builds after small edits. In the tree's tools/ beside count_work.py."""
import sys, os, json, time, copy, contextlib, tempfile, shutil, subprocess, urllib.parse, urllib.error
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import count_work as C
engine, what = sys.argv[1], sys.argv[2].split(",")
f = os.path.realpath(tempfile.mkdtemp(prefix="count-work-disc-"))
def ff(*a): subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True, stdin=subprocess.DEVNULL)
def q(**k): return urllib.parse.urlencode(k)
def show(name, w, note=""):
    r = w.row(); enc = sum(1 for n, x in w.programs if n == "ffmpeg" and any(v in x for v in ("mpeg2video", "libx264", "libx265") ) and "pipe:1" not in x)
    print(f"{name:46}{r['ffmpeg']:5} {r['ffprobe']:5} {r['other']:4} again {r['again']:3}  enc {enc:2} | read {r['read']/1e6:7.1f} MB cpu {r['cpu']:6.2f} peak {r['peak']/1e6:6.1f} {note}", flush=True)
    for n, x in w.repeated: print("       again:", n, " ".join(x)[:420])
try:
    d = C.make_project(f, 2, 3, seconds=8)
    m = os.path.join(f, "media")
    ff("-f", "lavfi", "-i", "sine=frequency=300:duration=20", os.path.join(m, "song.wav"))
    ff("-f", "lavfi", "-i", "aevalsrc='0.4*sin(2*PI*220*t)*gt(mod(t,2),1)':d=5", os.path.join(m, "voice.wav"))
    ff("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:duration=9", "-f", "lavfi", "-i", "sine=duration=9", "-vf", "pad=320:240:0:30", "-pix_fmt", "yuv420p", os.path.join(m, "bars.mp4"))
    for n in os.listdir(m): os.utime(os.path.join(m, n), (1.7e9, 1.7e9))
    P = os.path.join(f, "project.oncemore.json")
    def write(d): json.dump(d, open(P, "w"), indent=1)
    if "sound" in what or "picture" in what:
        t = d["titles"][0]
        t["source"] = "media/bars.mp4"
        t["adjust"] = {"crop": {"x": 0, "y": .125, "w": 1, "h": .75}, "warmth": .3, "brightness": .1}
        t["overlays"] = [{"text": "Hello", "x": 100, "y": 100, "size": 40, "start": 1, "end": 5}, {"file": "media/back.png", "x": 500, "y": 50, "w": 100}]
        d["titles"][1]["clips"] = [{"source": "media/t2.mp4", "in": 0, "out": 3}, {"source": "media/t3.mp4", "in": 1, "out": 4, "transition": "fade"}]
        d["titles"][1].pop("source", None); d["titles"][1].pop("chapters", None)
    if "sound" in what:
        t["audio"] = {"loudness": -23, "music": [{"file": "media/song.wav", "duck_db": 12, "volume_db": -6}], "voice": [{"file": "media/voice.wav", "start": 1, "denoise_db": 6}], "denoise_db": 6}
        t["fade"] = {"in": .5, "out": .5}
        d["titles"][1]["audio"] = {"music": [{"file": "media/song.wav", "duck_db": 12}]}
    write(d)
    with contextlib.closing(C.Counted(engine, f)) as c:
        def do(name, fn, note=None):
            with c.work() as w:
                try: r = fn()
                except urllib.error.HTTPError as e: r = None; print("  !!", name, e.code, e.read()[:500])
            show(name, w, note(r) if note and r is not None else ""); return r
        def twice(name, fn, note=None): r = do(name, fn, note); do(name + " (again)", fn, note); return r
        def job(r):
            since = 0; last = None
            while True:
                x = c.call(f"/api/jobs/{r['job']}?since={since}")
                ev = x.get("events") or []; since += len(ev)
                for e in ev:
                    if e.get("event") in ("error",): print("   error:", str(e)[:600])
                    if e.get("event") in ("result", "done"): last = e
                if x.get("done"): return last or x
                time.sleep(.1)
        def build(name, **o): return do(name, lambda: job(c.call("/api/build", {"kind": "folder", "project": d, **o})))
        def put(): 
            write(d); 
            try: c.call("/api/project", {"project": d}, "PUT")
            except urllib.error.HTTPError as e: print("  put:", e.code, e.read()[:300])
        c.call("/api/state")
        twice("menu_check", lambda: c.call("/api/menu_check", {"project": d}))
        if "picture" in what or "sound" in what:
            spec = json.dumps({"format": "dvd", "standard": "PAL", "aspect": "16:9", **t["adjust"]})
            twice("title_frame", lambda: c.call("/api/title_frame?" + q(path="media/bars.mp4", t=2, w=960, spec=spec)))
            twice("black_bars", lambda: c.call("/api/black_bars?" + q(path="media/bars.mp4")))
            for o in t["overlays"]: twice("overlay", lambda: c.call("/api/overlay?" + q(path="media/bars.mp4", spec=json.dumps({"format": "dvd", "standard": "PAL", "aspect": "16:9", "overlay": o}))))
            t["overlays"][0]["x"] = 120
            do("overlay moved", lambda: c.call("/api/overlay?" + q(path="media/bars.mp4", spec=json.dumps({"format": "dvd", "standard": "PAL", "aspect": "16:9", "overlay": t["overlays"][0]}))))
        if "sound" in what:
            twice("speech", lambda: c.call("/api/speech", {"path": "media/bars.mp4", "stream": 0}))
            for i in ("t1", "t2"):
                twice("mix_levels " + i, lambda: c.call("/api/mix_levels", {"project": d, "title": i, "track": 0}))
            def pre(i, fr=0):
                r = c.call("/api/sound_preview", {"project": d, "title": i, "track": 0, "from": fr, "wait": True})
                c.call("/api/sound_preview?" + q(id=r["id"])); return r
            for i in ("t1", "t2"): twice("sound_preview " + i, lambda: pre(i))
            do("sound_preview t1 from 3 s", lambda: pre("t1", 3))
            t["audio"]["music"][0]["volume_db"] = -10
            do("sound_preview t1, song softer", lambda: pre("t1"))
            do("mix_levels t1, song softer", lambda: c.call("/api/mix_levels", {"project": d, "title": "t1", "track": 0}))
        if "designs" in what:
            twice("designs", lambda: c.call("/api/designs"))
            twice("stills quick", lambda: c.call("/api/stills", {"project": d, "quick": True}))
            s = twice("stills", lambda: c.call("/api/stills", {"project": d}))
            pics = [{k: x[k] for k in ("title", "time", "score")} for x in s["stills"]]
            print("   stills", len(pics))
            x = s["stills"][0]; twice("still", lambda: c.call("/api/still?" + q(key=x["key"], time=x["time"], w=480)))
            do("still blurred", lambda: c.call("/api/still?" + q(key=x["key"], time=x["time"], w=480, bl=8)))
            body = {"project": d, "words": {"heading": "Spring", "lang": "en"}, "pictures": pics}
            twice("designs_fill (all 12)", lambda: c.call("/api/designs_fill", body))
            body2 = {**body, "words": {"heading": "Spring evening", "lang": "en"}}
            do("designs_fill, another heading", lambda: c.call("/api/designs_fill", body2))
            r = twice("designs_make candle", lambda: c.call("/api/designs_make", {**body, "design": "candle", "first": True}))
            d = r["project"]; put()
            twice("menu_check of the design", lambda: c.call("/api/menu_check", {"project": d}))
            mm = d["menus"][0]["id"]; mm = next((x["id"] for x in d["menus"] if x.get("design")), mm)
            for h in ("", " (again)"): do("designs_change all" + h, lambda: c.call("/api/designs_change", {"project": d, "menu": mm, "words": {"lang": "en"}, "all": True}))
            twice("preview of the design", lambda: c.call("/api/preview", {"project": d, "menu": mm, "button": None, "outline": True}))
        if "build" in what:
            build("build"); build("build again")
            if "sound" in what:
                t["audio"]["music"][0]["volume_db"] = -12; put(); build("build, song softer")
                t["fade"]["out"] = 1; put(); build("build, longer fade")
            if "picture" in what or "sound" in what:
                t["overlays"][0]["x"] = 140; put(); build("build, text moved")
            d["titles"][2]["name"] = "New name"; put(); build("build, a name changed")
            d["menus"][0]["buttons"][0]["label"] = "Other"; put(); build("build, a label changed")
            out = os.path.join(f, "output"); print("   output", sorted(os.listdir(out)))
        if "reopen" in what:
            out = os.path.join(f, "output"); disc = next(os.path.join(a) for a, b, _ in os.walk(f) if "VIDEO_TS" in b); 
            twice("reopen_dirs", lambda: c.call("/api/reopen_dirs?" + q(path=out)))
            twice("reopen_disc", lambda: c.call("/api/reopen_disc?" + q(path=disc)), lambda r: str(r)[:120])
            r = twice("reopen_titles", lambda: c.call("/api/reopen_titles?" + q(path=disc)), lambda r: str(len(r.get("titles", []))) + " titles")
            do("reopen_import", lambda: job(c.call("/api/reopen_import", {"path": disc, "titles": [{"number": x["number"]} for x in r["titles"]], "project": d})))
            do("reopen_import again", lambda: job(c.call("/api/reopen_import", {"path": disc, "titles": [{"number": x["number"]} for x in r["titles"]], "project": d})))
            do("reopen_disc: the image", lambda: job(c.call("/api/reopen_disc", {"path": disc})))
        if "try" in what:
            disc = next(os.path.join(a) for a, b, _ in os.walk(f) if "VIDEO_TS" in b); du = sum(os.path.getsize(os.path.join(a, x)) for a, _, z in os.walk(disc) for x in z) / 1e6
            def tr(*a):
                r = subprocess.run([c.engine, "cli", "try", disc, *a], env=c.env, stdin=subprocess.DEVNULL, capture_output=True, text=True); return (r.stdout + r.stderr)[-160:].replace("\n", " | ")
            print("   disc", round(du, 1), "MB")
            twice("try (cli)", tr, str); twice("try with the project (cli)", lambda: tr("--project", f), str)
finally: shutil.rmtree(f, ignore_errors=True)
