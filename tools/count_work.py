#!/usr/bin/env python3
"""What the app starts, reads and asks for at each thing a person does (DECISIONS §505).

    python tools/count_work.py --engine rust/target/debug/oncemore-core [--menus 10] [--titles 30] [--json out.json] [--detail]

It makes a disc of that many menus and titles, serves it with the Rust engine and opens the page in a browser. The
programs the engine finds on PATH are small stand-ins that write down how they were started and then become the real
program. For each action it prints

    ffmpeg, ffprobe, other   programs started
    again                    those started before with the same words on the same files: done twice
                             (a build's own menu folder is not looked into, so a menu drawn anew because its text
                             changed counts here too; the actions below change none between their builds)
    read                     the bytes the engine and its programs read (/proc/<pid>/io: files and pipes)
    cpu                      processor seconds of the engine and its programs
    peak                     the most memory the engine itself held during the action (VmHWM)
    asked                    requests of the page, and the bytes of their answers
    asked again              those with the same question and the same answer as one before, and their bytes

`Counted` is what the tests use: `with counted.work() as w: ...` and then `w.starts`, `w.again`. Linux only.
"""

import argparse
import base64
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAMS = ("ffmpeg", "ffprobe", "fc-match", "fc-list", "fc-scan", "xorriso", "genisoimage", "mkisofs", "growisofs",
            "isoinfo", "spumux", "xdg-open")
# (a folder of its own for each piece of work: another name each time)
TEMPORARY = re.compile(r"/[^\s:'\\]*?/(oncemore-[a-z0-9]+)-[A-Za-z0-9_]{6,}")
WRITER = re.compile(r"\.\d+-\d+(?=\.(part|tmp)\b)")
PROC = os.path.isdir("/proc/self")      # (bytes read, processor time and memory: Linux only; the programs anywhere)
STAND_IN = """#!/bin/sh
{{ printf '%s\\0' {name} "$@"; printf '\\1'; pwd
  case "$PWD" in *oncemore-*) cksum -- * 2>/dev/null;; esac
  for a in "$@"; do case "$a" in *oncemore-*) [ -f "$a" ] && cksum < "$a";; esac; done; }} > {log}/$$.new 2>/dev/null
mv {log}/$$.new {log}/$(date +%s%N)-$$
exec {real} "$@"
"""


class Work:
    """What one action did: `programs` is a list of (name, its words); see the names at the top of this file."""

    def __init__(self):
        self.programs, self.repeated = [], []
        self.read = self.cpu = self.peak = 0
        self.asked, self.asked_again = [], []

    @property
    def starts(self):
        return len(self.programs)

    @property
    def again(self):
        return len(self.repeated)

    def of(self, name):
        return sum(1 for n, _ in self.programs if n == name)

    def row(self):
        other = self.starts - self.of("ffmpeg") - self.of("ffprobe")
        return {"ffmpeg": self.of("ffmpeg"), "ffprobe": self.of("ffprobe"), "other": other, "again": self.again,
                "read": self.read, "cpu": round(self.cpu, 2), "peak": self.peak,
                "asked": len(self.asked), "asked_bytes": sum(a[-1] for a in self.asked),
                "asked_again": len(self.asked_again), "asked_again_bytes": sum(a[-1] for a in self.asked_again)}


class Counted:
    """The Rust engine serving `folder`, its programs counted. `env`: more of its environment."""

    def __init__(self, engine, folder, env=None):
        self.home = tempfile.mkdtemp(prefix="count-work-")
        self.log = os.path.join(self.home, "log")
        shims = os.path.join(self.home, "bin")
        os.makedirs(self.log)
        os.makedirs(shims)
        for name in PROGRAMS:
            real = os.environ.get("ONCEMORE_" + name.upper()) or shutil.which(name)
            if real:
                with open(os.path.join(shims, name), "w", encoding="utf-8") as f:
                    f.write(STAND_IN.format(name=name, log=self.log, real=real))
                os.chmod(os.path.join(shims, name), 0o755)
                os.utime(os.path.join(shims, name), (1.7e9, 1.7e9))    # (a program installed long ago)
        e = {k: v for k, v in os.environ.items() if not re.fullmatch(r"ONCEMORE_(FF|XORR|GENI|MKIS).*", k)}
        # (named as well: on a Mac the engine takes an ffmpeg of its own places before the one on PATH)
        e.update({"ONCEMORE_" + n.upper(): os.path.join(shims, n) for n in ("ffmpeg", "ffprobe") if n in os.listdir(shims)})
        e.update({"PATH": shims + os.pathsep + e.get("PATH", ""), "HOME": self.home, "ONCEMORE_UPDATE_AT_START": "0",
                  "ONCEMORE_CONFIG": os.path.join(self.home, "config"), "ONCEMORE_CACHE": os.path.join(self.home, "cache"),
                  "ONCEMORE_TEMPLATES": os.path.join(self.home, "library", "templates"),
                  "ONCEMORE_GUI_STATIC": os.path.join(ROOT, "oncemore", "gui", "static")}, **(env or {}))
        self.env, self.engine, self.seen, self.answers = e, os.path.abspath(engine), {}, {}
        self.proc = subprocess.Popen([self.engine, "gui", folder, "--no-browser", "--port", "0"], env=e,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        said = ""
        while "#token=" not in said:
            line = self.proc.stderr.readline()
            if not line:
                raise RuntimeError(f"the engine did not start: {said}")
            said += line
        self.base, self.token = re.search(r"(http://127\.0\.0\.1:\d+)/#token=(\S+)", said).groups()
        self._asked = []
        self.reader = threading.Thread(target=self.proc.stderr.read, daemon=True)
        self.reader.start()

    def close(self):
        self.proc.terminate()
        self.proc.wait()
        self.reader.join(10)
        self.proc.stderr.close()
        shutil.rmtree(self.home, ignore_errors=True)

    def call(self, path, body=None, method=None, raw=None):
        """The answer: JSON read, anything else as its bytes."""
        data = raw if raw is not None else None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method or ("GET" if data is None else "POST"),
                                     headers={"X-Oncemore-Token": self.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            got = r.read()
            return json.loads(got) if "json" in r.headers.get("Content-Type", "") else got

    def watch(self, page):
        """The requests of a browser's page are counted too (those its own cache answers are not)."""
        cdp, asked = page.context.new_cdp_session(page), {}
        cdp.send("Network.enable", {"maxTotalBufferSize": 200 << 20, "maxResourceBufferSize": 50 << 20})

        def sent(e):
            r = e["request"]
            if r["url"].startswith(self.base):
                asked[e["requestId"]] = [r["method"], re.sub(r"[?&]token=[^&]*", "", r["url"][len(self.base):]),
                                         hashlib.sha256(r.get("postData", "").encode()).hexdigest()]

        def done(e):
            if e["requestId"] in asked:
                self._asked.append((*asked.pop(e["requestId"]), (cdp, e["requestId"])))
        cdp.on("Network.requestWillBeSent", sent)
        cdp.on("Network.requestServedFromCache", lambda e: asked.pop(e["requestId"], None))
        cdp.on("Network.responseReceived", lambda e: e["response"].get("fromDiskCache") and asked.pop(e["requestId"], None))
        cdp.on("Network.loadingFinished", done)

    @staticmethod
    def _body(cdp, request):
        try:
            r = cdp.send("Network.getResponseBody", {"requestId": request})
            return base64.b64decode(r["body"]) if r["base64Encoded"] else r["body"].encode()
        except Exception:  # noqa: BLE001 (a video's piece, or an answer the page has left)
            return b""

    def _io(self):
        if not PROC:
            return 0, 0
        with open(f"/proc/{self.proc.pid}/io", encoding="ascii") as f:
            read = int(re.search(r"rchar: (\d+)", f.read()).group(1))
        with open(f"/proc/{self.proc.pid}/stat", encoding="ascii") as f:
            cpu = sum(map(int, f.read().rsplit(")", 1)[1].split()[11:15])) / os.sysconf("SC_CLK_TCK")
        return read, cpu

    def peak(self, what="VmHWM"):
        """The most memory the engine has had, in bytes (0 where the system does not say)."""
        if not PROC:
            return 0
        with open(f"/proc/{self.proc.pid}/status", encoding="ascii") as f:
            return int(re.search(what + r":\s+(\d+)", f.read()).group(1)) * 1024

    def _started(self):
        for name in sorted(n for n in os.listdir(self.log) if not n.endswith(".new")):
            path = os.path.join(self.log, name)
            with open(path, "rb") as f:
                words, _, rest = f.read().decode("utf-8", "surrogateescape").partition("\1")
            os.unlink(path)
            words = words.split("\0")[:-1]
            files = [(w, os.stat(w).st_size, os.stat(w).st_mtime_ns) for w in words[1:]
                     if "oncemore-" not in os.path.basename(os.path.dirname(w)) and os.path.isfile(w)]
            plain = [WRITER.sub("", TEMPORARY.sub(r"/\1", w)) for w in words]
            yield words[0], plain[1:], repr((plain, TEMPORARY.sub(r"/\1", rest), files))

    @contextlib.contextmanager
    def work(self):
        """What is started, read and asked for in the block."""
        w = Work()
        list(self._started_into(Work()))
        self._asked.clear()
        if PROC:
            with open(f"/proc/{self.proc.pid}/clear_refs", "w", encoding="ascii") as f:
                f.write("5")  # (VmHWM begins again)
        read, cpu = self._io()
        yield w
        after = self._io()
        w.read, w.cpu, w.peak = after[0] - read, after[1] - cpu, self.peak()
        list(self._started_into(w))
        for *a, answer in self._asked:
            got = self._body(*answer)
            a = (*a, hashlib.sha256(got).hexdigest(), len(got))
            w.asked.append(a)
            if self.answers.get(a[:3]) == a[3] and a[0] != "PUT":
                w.asked_again.append(a)
            self.answers[a[:3]] = a[3]

    def _started_into(self, w):
        for name, words, key in self._started():
            w.programs.append((name, words))
            if key in self.seen:
                w.repeated.append((name, words))
            self.seen[key] = True
            yield name


def make_project(folder, menus=10, titles=30, seconds=4, fmt="dvd"):
    """A disc of `menus` menus (labels, a third of them with thumbnails) and `titles` recordings with chapters."""
    media = os.path.join(folder, "media")
    os.makedirs(media, exist_ok=True)
    one = os.path.join(media, "t1.mp4")
    subprocess.run([shutil.which("ffmpeg"), "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"testsrc=size=320x180:rate=25:duration={seconds}", "-f", "lavfi", "-i",
                    f"sine=frequency=440:duration={seconds}", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", one], check=True, stdin=subprocess.DEVNULL)
    subprocess.run([shutil.which("ffmpeg"), "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "gradients=size=720x480:duration=1:seed=3", "-frames:v", "1", os.path.join(media, "back.png")],
                   check=True, stdin=subprocess.DEVNULL)
    for k in range(2, titles + 1):
        shutil.copy2(one, os.path.join(media, f"t{k}.mp4"))
    each = -(-titles // menus)
    data = {"version": 1, "disc": {"label": "COUNT", "standard": "PAL", "aspect": "16:9", "first_play": "menu:m1"},
            "titles": [{"id": f"t{k}", "name": f"Title {k}", "source": f"media/t{k}.mp4", "chapters": [0, 1, 2]}
                       for k in range(1, titles + 1)], "menus": []}
    if fmt != "dvd":
        data["disc"].update({"format": fmt, "standard": "NTSC"})
    for m in range(1, menus + 1):
        mine = range((m - 1) * each + 1, min(titles, m * each) + 1)
        buttons = []
        for i, k in enumerate(mine):
            b = {"id": f"b{k}", "label": f"Title {k}", "x": 80 + 200 * (i % 3), "y": 120 + 130 * (i // 3), "size": 24,
                 "action": f"title:t{k}"}
            if m % 3 == 1:
                b["thumbnail"] = {"time": 1, "x": b["x"], "y": b["y"], "w": 150, "h": 84}
                b["y"] += 90
            buttons.append(b)
        for i, to in enumerate([m - 1 or menus, m % menus + 1]):
            buttons.append({"id": f"go{i}", "label": ["Back", "Next"][i], "x": 80 + 300 * i, "y": 500, "size": 24,
                            "action": f"menu:m{to}"})
        data["menus"].append({"id": f"m{m}", "background": "media/back.png", "buttons": buttons,
                              "texts": [{"text": f"Page {m}", "x": 80, "y": 50, "size": 36}]})
    for name in os.listdir(media):
        os.utime(os.path.join(media, name), (1.7e9, 1.7e9))    # (recordings made a while ago, as people's are)
    path = os.path.join(folder, "project.oncemore.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return data


def still(page, ms=700):
    """Until the page has asked for nothing for a while and waits for nothing."""
    page.wait_for_function("() => S.saveState === 'saved' && !S.saveTimer && !S.previewBusy")
    page.evaluate("""(ms) => new Promise((ok) => { let n = -1, at = Date.now();
      const look = () => { const now = performance.getEntriesByType('resource').length;
        if (now !== n) { n = now; at = Date.now(); if (n > 5000) performance.clearResourceTimings(); }
        if (Date.now() - at > ms) ok(); else setTimeout(look, 50); }; look(); })""", ms)


def actions(c, page, folder, build=True):
    """(what is done, a function that does it) one after the other."""
    base = f"{c.base}/#token={c.token}"

    def opened():
        if page.url.startswith(c.base):
            page.reload()
        else:
            page.goto(base)
        page.wait_for_function("() => typeof S === 'object' && S.project && S.menuCheck")
        page.evaluate("() => performance.setResourceTimingBufferSize(20000)")
        still(page)

    def view(v, id=None):
        return lambda: (page.evaluate("([v, i]) => select(v, i)", [v, id]), still(page))

    def edit(js):
        def run():
            page.evaluate("() => { S.menuCheck = null; }")
            page.evaluate(js)
            page.wait_for_function("() => S.menuCheck")
            still(page)
        return run

    def preview():
        page.wait_for_selector("#exact")
        page.evaluate("() => { if (S.preview && !S.spView) { S.preview = null; renderMain(); } }")
        page.click("#exact")
        page.wait_for_function("() => S.preview && !S.previewBusy", timeout=120000)
        still(page)

    def monitor():
        page.evaluate("() => select('title', 't1')")
        page.click("#play")
        page.wait_for_function("() => { const v = $('#player'); return v && !v.hidden && v.currentTime > 0; }", timeout=120000)
        page.wait_for_function("() => $('#player').hidden", timeout=120000)      # (played to its end)
        still(page)

    def built():
        r = subprocess.run([c.engine, "cli", "build", folder, "-o", os.path.join(c.home, "disc"), "--json"],
                           env=c.env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stdout[-2000:] + r.stderr[-2000:])

    yield "open the project", opened
    yield "open it again (reload)", opened
    yield "a label changed", edit("() => commit((p) => { p.menus[1].buttons[0].label = 'Another name'; })")
    yield "a title's name changed", edit("() => commit((p) => { p.titles[3].name = 'A name'; })")
    yield "a menu", view("menu", "m1")
    yield "its preview", preview
    yield "its preview again", preview
    yield "a second menu", view("menu", "m2")
    yield "its preview (2)", preview
    for v, i in [("disc", None), ("title", "t1"), ("title", "t2"), ("title", "t1"), ("flow", None), ("sim", None),
                 ("menu", "m1"), ("disc", None), ("flow", None), ("sim", None)]:
        yield f"view {v} {i or ''}".strip(), view(v, i)
    yield "the Monitor plays", monitor
    if build:
        yield "build", built
        yield "build again", built


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", required=True)
    ap.add_argument("--menus", type=int, default=10)
    ap.add_argument("--titles", type=int, default=30)
    ap.add_argument("--format", default="dvd", choices=("dvd", "bluray"))
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--detail", action="store_true", help="the programs and requests that were done again")
    a = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright
    folder = os.path.realpath(tempfile.mkdtemp(prefix="count-work-disc-"))
    rows = []
    try:
        make_project(folder, a.menus, a.titles, fmt=a.format)
        with contextlib.closing(Counted(a.engine, folder)) as c, sync_playwright() as p:
            sys.path.insert(0, ROOT)
            from tests import test_gui
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            page.on("dialog", lambda d: d.accept())
            c.watch(page)
            print(f"{'':26}ffmpeg ffprobe other again |  read MB   cpu s  peak MB | asked    KB again    KB")
            for name, do in actions(c, page, folder, not a.no_build):
                if name.startswith("build"):
                    # (the command line's own process: its programs, its reading and time)
                    before = resource_of_children()
                    with c.work() as w:
                        do()
                    after = resource_of_children()
                    w.cpu, w.read, w.peak = after[0] - before[0], after[1] - before[1], after[2]
                else:
                    with c.work() as w:
                        do()
                r = w.row()
                rows.append({"action": name, **r})
                print(f"{name:26}{r['ffmpeg']:6} {r['ffprobe']:7} {r['other']:5} {r['again']:5} | {r['read'] / 1e6:8.1f} {r['cpu']:7.2f} "
                      f"{r['peak'] / 1e6:8.1f} | {r['asked']:5} {r['asked_bytes'] / 1e3:5.0f} {r['asked_again']:5} {r['asked_again_bytes'] / 1e3:5.0f}",
                      flush=True)
                if a.detail:
                    for n, words in w.repeated:
                        print("      again:", n, " ".join(words)[:230])
                    for x in w.asked_again:
                        print("      asked again:", x[0], x[1][:120], x[-1])
            browser.close()
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=1)


def resource_of_children():
    """(processor seconds, bytes read, the most memory of one) of this process's ended children."""
    import resource
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    with open("/proc/self/io", encoding="ascii") as f:
        read = int(re.search(r"rchar: (\d+)", f.read()).group(1))
    return r.ru_utime + r.ru_stime, read, r.ru_maxrss * 1024


if __name__ == "__main__":
    main()
