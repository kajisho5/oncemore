"""Start an engine's `gui <project> --no-browser` and check that its server
answers as the app needs it to (DECISIONS §418):

* it prints `http://127.0.0.1:<port>/#token=<token>`, the line the app reads;
* a static file (index.html) comes back as it is in oncemore/gui/static;
* an API call without the token, or with a wrong one, is refused (401),
  and with it GET /api/state (one of the calls the Rust server answers
  already) gives the project and its checks: a project whose media are
  missing is not valid, and each missing file is named.

    python3 macos/engine_check.py PROJECT_DIR ENGINE [ARG ...]

ENGINE [ARG ...] is the command before `gui`: the Rust binary
(`Oncemore.app/Contents/MacOS/oncemore-core`) or `python3 -m oncemore`.
PROJECT_DIR is a copy of examples/basic (its media are not in the
repository, which is what the state check counts on). Standard library
only; macOS's own python3 runs it in macos/smoke_test.sh.
"""

import json
import os
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(ROOT, "oncemore", "gui", "static")
URL_LINE = re.compile(r"http://127\.0\.0\.1:([0-9]+)/#token=([A-Za-z0-9_-]+)")
MISSING = ["media/menu_bg.png", "media/sample_a.mp4", "media/sample_b.mp4"]


def wait_for_url(proc, seconds):
    """The first URL line the engine prints (stdout and stderr joined, as
    the app reads them), or None when it does not come in time."""
    found = {}
    seen = []

    def read():
        for line in proc.stdout:
            seen.append(line)
            m = URL_LINE.search(line)
            if m and "url" not in found:
                found["url"] = m
                done.set()
        done.set()

    done = threading.Event()
    threading.Thread(target=read, daemon=True).start()
    done.wait(seconds)
    return found.get("url"), seen


def request(port, path, token=None, body=None):
    headers = {"Content-Type": "application/json"} if body is not None else {}
    if token is not None:
        headers["X-Oncemore-Token"] = token
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers,
                                 data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def check(port, token):
    """The checks once the server is up; raises AssertionError on the first
    that fails."""
    status, data = request(port, "/")
    assert status == 200, f"GET / -> {status}"
    with open(os.path.join(STATIC, "index.html"), "rb") as f:
        assert data == f.read(), "GET / is not oncemore/gui/static/index.html"
    print("static: / is index.html")

    status, data = request(port, "/api/state")
    assert status == 401, f"state without the token -> {status} {data[:200]!r}"
    status, data = request(port, "/api/state", "wrong")
    assert status == 401, f"state with a wrong token -> {status} {data[:200]!r}"
    print("token: refused without it and with a wrong one")

    status, data = request(port, "/api/state", token)
    assert status == 200, f"state -> {status} {data[:400]!r}"
    state = json.loads(data)
    label = ((state.get("project") or {}).get("disc") or {}).get("label")
    assert label == "SAMPLE_DISC", f"the project read: {label!r}"
    check = state.get("check") or {}
    assert check.get("valid") is False, check
    issues = check.get("issues") or []
    assert all(i.get("code") == "file_not_found" for i in issues), issues
    files = sorted(i.get("params", {}).get("file") for i in issues)
    assert files == MISSING, files
    print(f"state: the project read and checked, {len(issues)} missing files named")


def main(argv):
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    project, engine = argv[1], argv[2:]
    proc = subprocess.Popen(engine + ["gui", project, "--no-browser"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, text=True, errors="replace")
    try:
        m, seen = wait_for_url(proc, 60)
        if m is None:
            print("the engine printed no URL line; it said:\n" + "".join(seen), file=sys.stderr)
            return 1
        port, token = int(m.group(1)), m.group(2)
        print(f"startup: {m.group(0).split('#')[0]} with a token of {len(token)} characters")
        try:
            check(port, token)
        except AssertionError as e:
            print(f"engine check failed: {e}", file=sys.stderr)
            return 1
        print("engine check passed")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
