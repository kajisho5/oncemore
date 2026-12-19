"""The Rust port of the GUI server's frame (rust/src/gui, DECISIONS §416)
against oncemore/gui/server.py.

Both servers are started as the Mac app starts them (`gui <dir>
--no-browser`, the address read from what they print) on the same project
folder, a copy of examples/basic with a picture, a subtitle file and a name
list beside it. The same requests, written as raw bytes on a socket, go to
each: the token right, wrong and missing, the Host header right and wrong,
the static files, every handler wired to the Rust ports with real inputs,
and broken requests (long lines, too many headers, bad versions, unknown
methods, bad JSON and lengths). The answers are compared whole: status
line, every header but Date and Server, and the body, after the per-launch
token and port and the clock's times are put in words.

Each server gets the project folder as it was before the other's requests
and an empty config folder (both are put back between them), so the two
see the same history. The programs (ffmpeg, the font list) are kept out of
PATH, so neither asks them anything.

The handlers that need modules not ported yet answer 501 with the code
`not_ported` from the Rust server; that is checked for each of them.

The existing browser tests (tests/test_gui.py and the other *_gui tests)
start the Python server in the test's own process and read its App object,
so they cannot be pointed at the Rust server; a Playwright check here opens
the page from the Rust server instead and edits the project through it.

Imported by tests/test_rust_parity.py, so it runs in CI's parity step,
which fails on any skip.
"""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARGO = shutil.which("cargo")
ADDRESS = re.compile(r"http://127\.0\.0\.1:([0-9]+)/#token=([A-Za-z0-9_-]+)")

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover - optional dev dependency
    PLAYWRIGHT = False



def _png():
    """A 2x2 red PNG, made here so the test needs no files."""
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\0" + b"\xff\0\0" * 2 for _ in range(2))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


PNG = _png()
SRT = b"1\n00:00:01,000 --> 00:00:02,000\nHello\n"


def build_rust():
    out = subprocess.run([CARGO, "build", "--release", "--manifest-path", os.path.join(ROOT, "rust", "Cargo.toml"),
                          "--message-format=json-render-diagnostics"], capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError("cargo build failed:\n" + out.stderr)
    for line in out.stdout.splitlines():
        msg = json.loads(line)
        if (msg.get("reason") == "compiler-artifact" and msg.get("executable")
                and msg["target"]["name"] == "oncemore-core"):
            return msg["executable"]
    raise RuntimeError("cargo built no oncemore-core executable")


class Server:
    """A server started as the Mac app starts it: the address read from its
    standard error."""

    def __init__(self, cmd, env):
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env, cwd=ROOT)
        self.lines = []
        while True:
            line = self.proc.stderr.readline().decode()
            if not line:
                self.proc.kill()
                raise RuntimeError("the server stopped:\n" + "".join(self.lines))
            self.lines.append(line)
            m = ADDRESS.search(line)
            if m:
                break
        self.lines.append(self.proc.stderr.readline().decode())
        self.port, self.token = int(m.group(1)), m.group(2)

    def close(self):
        self.proc.kill()
        self.proc.wait()
        self.proc.stderr.close()

    def raw(self, data, timeout=30):
        """The bytes answered to `data` (the connection read to its end)."""
        s = socket.create_connection(("127.0.0.1", self.port), timeout=timeout)
        out = b""
        try:
            s.sendall(data)
            while True:
                chunk = s.recv(1 << 16)
                if not chunk:
                    break
                out += chunk
        except ConnectionResetError:
            out += b"<reset>"
        finally:
            s.close()
        return out


def requests(folder, outside):
    """(name, raw request) for every request, the token, port and Host
    written as {token}, {port}; the folder's paths filled in."""
    def req(method, path, body=None, token=True, host="127.0.0.1:{port}", extra=""):
        head = f"{method} {path} HTTP/1.1\r\n"
        if host is not None:
            head += f"Host: {host}\r\n"
        if token:
            head += "X-Oncemore-Token: {token}\r\n"
        if body is not None:
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            head += f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n"
        return head.encode() + extra.encode() + b"\r\n" + (body or b"")

    with open(os.path.join(folder, "project.oncemore.json"), encoding="utf-8") as f:
        project = json.load(f)
    with open(os.path.join(ROOT, "examples", "batch", "sessions.csv"), "rb") as f:
        csv = f.read()
    with open(os.path.join(ROOT, "examples", "recital", "teams-template.xlsx"), "rb") as f:
        xlsx = f.read()
    script = "$n = 3; $m = $n + 1; if ($n == 3) { play menu:main; } else { play title:t1; }"
    out = [
        # the token, the Host, the static files
        ("state", req("GET", "/api/state")),
        ("state, no token", req("GET", "/api/state", token=False)),
        ("state, wrong token", req("GET", "/api/state", token=False, extra="X-Oncemore-Token: nope\r\n")),
        ("state, token in the query", req("GET", "/api/state?token={token}", token=False)),
        ("state, non-ASCII token", req("GET", "/api/state", token=False, extra="X-Oncemore-Token: \u00e9\r\n")),
        ("state, Host localhost", req("GET", "/api/state", host="localhost:{port}")),
        ("state, Host in capitals", req("GET", "/api/state", host="LOCALHOST:{port}")),
        ("state, other Host", req("GET", "/api/state", host="evil.example:{port}")),
        ("state, other port", req("GET", "/api/state", host="127.0.0.1:1")),
        ("state, no Host", req("GET", "/api/state", host=None)),
        ("page, other Host", req("GET", "/", host="evil.example")),
        ("page", req("GET", "/", token=False)),
        ("page, index.html", req("GET", "/index.html", token=False)),
        ("page, query", req("GET", "/?x=1", token=False)),
        ("page, HEAD", req("HEAD", "/", token=False)),
        ("app.js", req("GET", "/app.js", token=False)),
        ("app.css", req("GET", "/app.css", token=False)),
        ("tokens.css", req("GET", "/tokens.css", token=False)),
        ("favicon", req("GET", "/favicon.svg", token=False)),
        ("double slash", req("GET", "//app.css", token=False)),
        ("missing static", req("GET", "/nothing.js", token=False)),
        ("outside static", req("GET", "/../server.py", token=False)),
        ("outside static, quoted", req("GET", "/%2e%2e/server.py", token=False)),
        ("static folder", req("GET", "/static", token=False)),
        ("POST a page", req("POST", "/", body={}, token=False)),
        ("PUT a page", req("PUT", "/x", body={}, token=False)),
        ("no endpoint", req("GET", "/api/nothing")),
        ("no endpoint, POST", req("POST", "/api/nothing", body={})),
        ("state, POST", req("POST", "/api/state", body={})),
        ("state, HEAD", req("HEAD", "/api/state")),
        # the handlers
        ("recent", req("GET", "/api/recent")),
        ("templates", req("GET", "/api/templates")),
        ("queue", req("GET", "/api/queue")),
        ("no such job", req("GET", "/api/jobs/abcd1234")),
        ("no such job, POST", req("POST", "/api/jobs/abcd1234", body={})),
        ("job cancel", req("POST", "/api/job/cancel", body={})),
        ("job cancel, an id", req("POST", "/api/job/cancel", body={"id": "abcd1234"})),
        ("job pause", req("POST", "/api/job/pause", body={"pause": True})),
        ("job_cancel", req("POST", "/api/job_cancel", body={})),
        ("queue move", req("POST", "/api/queue_move", body={"id": "x", "step": 1})),
        ("queue move, no id", req("POST", "/api/queue_move", body={})),
        ("queue remove", req("POST", "/api/queue_remove", body={"id": "x"})),
        ("queue cancel", req("POST", "/api/queue_cancel", body={"id": "x"})),
        ("queue clear", req("POST", "/api/queue_clear", body={})),
        ("stop", req("POST", "/api/stop", body={"stop_id": "s1"})),
        ("stop, none", req("POST", "/api/stop", body={})),
        ("plan cancel", req("POST", "/api/chapters_plan_cancel", body={"plan": "p1"})),
        ("script", req("POST", "/api/script_check", body={"text": script})),
        ("script, broken", req("POST", "/api/script_check", body={"text": "if (g1 == { jump"})),
        ("script, empty", req("POST", "/api/script_check", body={})),
        ("template", req("POST", "/api/template", body={"template": "classic", "id": "m2", "back": "menu:main"})),
        ("template, saved project", req("POST", "/api/template", body={"template": "setup", "id": "m3"})),
        ("template, banner", req("POST", "/api/template", body={"template": "banner", "id": "m4", "project": project})),
        ("template, minimal", req("POST", "/api/template", body={"template": "minimal", "id": "m5", "project": project})),
        ("template, project a list", req("POST", "/api/template", body={"template": "minimal", "id": "m5",
                                                                         "project": [1]})),
        ("template, unknown", req("POST", "/api/template", body={"template": "nope", "id": "m2"})),
        ("template, no id", req("POST", "/api/template", body={"template": "classic"})),
        ("graph", req("POST", "/api/graph", body={"project": project})),
        ("graph, saved", req("POST", "/api/graph", body={})),
        ("graph, broken project", req("POST", "/api/graph", body={"project": {"version": 1, "disc": {}}})),
        ("convert chapter menu", req("POST", "/api/convert_chapter_menu", body={"project": project, "title": "t1"})),
        ("convert chapter menu, none", req("POST", "/api/convert_chapter_menu", body={"title": "t2"})),
        ("file, picture", req("GET", "/api/file?path=media/menu_bg.png")),
        ("file, picture by query token", req("GET", "/api/file?path=media/menu_bg.png&token={token}", token=False)),
        ("file, subtitle", req("GET", "/api/file?path=media/words.srt")),
        ("file, not served", req("GET", "/api/file?path=project.oncemore.json")),
        ("file, missing", req("GET", "/api/file?path=media/none.png")),
        ("file, outside", req("GET", "/api/file?path=../x.png")),
        ("file, absolute", req("GET", "/api/file?path=/etc/passwd")),
        ("stat", req("GET", "/api/stat?path=media/menu_bg.png")),
        ("stat, missing", req("GET", "/api/stat?path=media/none.png")),
        ("dirs", req("GET", "/api/dirs")),
        ("dirs, folder", req("GET", "/api/dirs?path=" + folder)),
        ("dirs, media", req("GET", f"/api/dirs?path={folder}/media&files=media")),
        ("dirs, iso", req("GET", f"/api/dirs?path={folder}&files=iso")),
        ("dirs, bad files", req("GET", f"/api/dirs?path={folder}&files=x")),
        ("dirs, relative", req("GET", "/api/dirs?path=media")),
        ("dirs, missing", req("GET", "/api/dirs?path=/no/such/folder")),
        ("names, csv", req("POST", "/api/names?name=sessions.csv", body=csv)),
        ("names, workbook", req("POST", "/api/names?name=teams.xlsx", body=xlsx)),
        ("names, other type", req("POST", "/api/names?name=x.doc", body=b"x")),
        ("names, broken workbook", req("POST", "/api/names?name=x.xlsx", body=b"not a zip")),
        ("upload", req("POST", "/api/upload?name=new%20picture.png", body=PNG)),
        ("upload again", req("POST", "/api/upload?name=new%20picture.png", body=PNG)),
        ("upload, unsafe name", req("POST", "/api/upload?name=../../x.png", body=PNG)),
        ("upload, other type", req("POST", "/api/upload?name=x.exe", body=b"x")),
        ("link", req("POST", "/api/link_media", body={"path": outside})),
        ("link, missing", req("POST", "/api/link_media", body={"path": outside + ".none"})),
        ("link, no path", req("POST", "/api/link_media", body={})),
        ("media remove", req("POST", "/api/media_remove", body={"path": "media/new picture.png"})),
        ("media remove, used", req("POST", "/api/media_remove", body={"path": "media/menu_bg.png"})),
        ("media remove, not media", req("POST", "/api/media_remove", body={"path": "project.oncemore.json"})),
        ("media remove, bad", req("POST", "/api/media_remove", body={"path": 3})),
        ("save", req("PUT", "/api/project", body={"project": dict(project, disc=dict(project["disc"],
                                                                                    label="SAVED"))})),
        ("save, conflict", req("PUT", "/api/project", body={"project": project, "rev": "0" * 20})),
        ("save, another folder", req("PUT", "/api/project", body={"project": project, "dir": "/"})),
        ("save, not an object", req("PUT", "/api/project", body={"project": [1]})),
        ("save, rev a number", req("PUT", "/api/project", body={"project": project, "rev": 3})),
        ("save, invalid", req("PUT", "/api/project", body={"project": {"version": 1}})),
        ("backups", req("GET", "/api/backups")),
        ("backup, bad name", req("GET", "/api/backup?name=../x.json")),
        ("backup, missing", req("GET", "/api/backup?name=project-20000101-000000.json")),
        ("new, exists", req("POST", "/api/new", body={})),
        ("new, bad standard", req("POST", "/api/new", body={"force": True, "standard": "SECAM"})),
        ("new, preset", req("POST", "/api/new", body={"force": True, "preset": "wedding-bluray", "label": "Ours"})),
        ("new, unknown preset", req("POST", "/api/new", body={"force": True, "preset": "nope"})),
        ("new, blank", req("POST", "/api/new", body={"force": True, "label": "BLANK", "aspect": "4:3"})),
        ("new, blank Blu-ray", req("POST", "/api/new", body={"force": True, "format": "bluray"})),
        # bodies the JSON reader refuses
        ("bad JSON", req("POST", "/api/stop", body=b"{nope")),
        ("JSON not an object", req("POST", "/api/stop", body=b"[1]")),
        ("JSON, long number", req("POST", "/api/stop", body=b'{"stop_id": ' + b"9" * 5000 + b"}")),
        ("JSON, not UTF-8", req("POST", "/api/stop", body=b'{"stop_id": "\xff"}')),
        ("Content-Length a word", b"POST /api/stop HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                                  b"X-Oncemore-Token: {token}\r\nContent-Length: ten\r\n\r\n{}"),
        ("Content-Length short", b"POST /api/stop HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                                 b"X-Oncemore-Token: {token}\r\nContent-Length: 1\r\n\r\n{}"),
        # broken requests
        ("long request line", b"GET /" + b"a" * 70000 + b" HTTP/1.1\r\n\r\n"),
        ("long header line", b"GET / HTTP/1.1\r\nX: " + b"a" * 70000 + b"\r\n\r\n"),
        ("too many headers", b"GET / HTTP/1.1\r\n" + b"".join(b"X%d: y\r\n" % i for i in range(101)) + b"\r\n"),
        ("HTTP/2", b"GET / HTTP/2.0\r\n\r\n"),
        ("bad version", b"GET / FOO/1.1\r\n\r\n"),
        ("bad version number", b"GET / HTTP/1.x\r\n\r\n"),
        ("HTTP/1.0", b"GET /app.css HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\n\r\n"),
        # (3.11 and 3.12 read headers after it, 3.13 none: the Host is read or not)
        ("HTTP/0.9", b"GET /\r\nHost: 127.0.0.1:{port}\r\n\r\n"),
        ("HTTP/0.9 POST", b"POST /\r\n"),
        ("unknown method", b"BREW / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n\r\n"),
        ("DELETE", b"DELETE /api/state HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n\r\n"),
        ("OPTIONS", b"OPTIONS * HTTP/1.1\r\n\r\n"),
        ("one word", b"GARBAGE\r\n\r\n"),
        ("four words", b"GET / HTTP/1.1 x\r\n\r\n"),
        ("empty line", b"\r\n"),
        ("header without colon", b"GET / HTTP/1.1\r\nnot a header\r\n\r\n"),
        ("folded header", b"GET /app.css HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nX: a\r\n b\r\n\r\n"),
        ("keep-alive asked", b"GET /favicon.svg HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                             b"Connection: keep-alive\r\n\r\n"
                             b"GET /favicon.svg HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n\r\n"),
        # the user's own libraries, settings and preferences (step 9c, DECISIONS §430)
        ("settings", req("GET", "/api/settings")),
        ("settings, put", req("PUT", "/api/settings", body={"cache_limit_gb": 20, "encoder_threads": 2,
                                                            "low_priority": True})),
        ("settings, bad limit", req("PUT", "/api/settings", body={"cache_limit_gb": "x"})),
        ("settings, bad threads", req("PUT", "/api/settings", body={"encoder_threads": -3})),
        ("settings, cache_dir a number", req("PUT", "/api/settings", body={"cache_dir": 5})),
        ("settings, cache_dir relative", req("PUT", "/api/settings", body={"cache_dir": "rel/x"})),
        ("settings, cache_dir", req("PUT", "/api/settings", body={"cache_dir": folder + "/sub"})),
        ("settings, cache_dir null", req("PUT", "/api/settings", body={"cache_dir": None, "low_priority": False})),
        ("prefs", req("GET", "/api/prefs")),
        ("prefs, set", req("POST", "/api/prefs", body={"lang": "ja", "zoom": 1.5, "panes": "wide"})),
        ("prefs, bad name", req("POST", "/api/prefs", body={"bad name!": 1})),
        ("prefs, bad value", req("POST", "/api/prefs", body={"lang": {"x": 1}})),
        ("prefs, a list", req("POST", "/api/prefs", body={"panes": [1, 2]})),
        ("prefs, remove", req("POST", "/api/prefs", body={"zoom": None})),
        ("prefs, again", req("GET", "/api/prefs")),
        ("update prefs", req("GET", "/api/update_prefs")),
        ("update prefs, set", req("POST", "/api/update_prefs", body={"at_start": True, "skip": "1.2.3"})),
        ("update prefs, bad", req("POST", "/api/update_prefs", body={"at_start": "yes"})),
        ("update prefs, bad skip", req("POST", "/api/update_prefs", body={"skip": "nope"})),
        ("update status", req("GET", "/api/update_status")),
        ("update reveal", req("POST", "/api/update_reveal", body={})),
        ("user templates", req("GET", "/api/user_templates")),
        ("save template", req("POST", "/api/save_template", body={"menu": project["menus"][0], "name": " Mine "})),
        ("save template, again", req("POST", "/api/save_template", body={"menu": project["menus"][0], "name": "Mine"})),
        ("save template, not a menu", req("POST", "/api/save_template", body={"menu": "x", "name": "M"})),
        ("apply template", req("POST", "/api/apply_template", body={"template": "mine", "id": "m9"})),
        ("apply template, given project", req("POST", "/api/apply_template",
                                              body={"template": "mine_2", "id": "m8", "project": project})),
        ("apply template, no id", req("POST", "/api/apply_template", body={"template": "mine"})),
        ("apply template, unknown", req("POST", "/api/apply_template", body={"template": "nope", "id": "m9"})),
        ("apply template, bad id", req("POST", "/api/apply_template", body={"template": "../x", "id": "m9"})),
        ("delete template", req("POST", "/api/delete_template", body={"template": "mine_2"})),
        ("delete template, again", req("POST", "/api/delete_template", body={"template": "mine_2"})),
        ("delete template, a number", req("POST", "/api/delete_template", body={"template": 5})),
        ("project templates", req("GET", "/api/project_templates")),
        ("save project template", req("POST", "/api/save_project_template", body={"name": "Show"})),
        ("save project template, given", req("POST", "/api/save_project_template",
                                             body={"name": "Show", "project": project})),
        ("save project template, not a project", req("POST", "/api/save_project_template",
                                                     body={"name": "X", "project": [1]})),
        ("rename project template", req("POST", "/api/rename_project_template",
                                        body={"template": "show", "name": "Our show"})),
        ("rename project template, unknown", req("POST", "/api/rename_project_template",
                                                 body={"template": "nope", "name": "x"})),
        ("import template, dry", req("POST", "/api/import_template", body={"template": "show"})),
        ("import template, dry, menus", req("POST", "/api/import_template", body={"template": "show_2", "project": project})),
        ("import template, titles", req("POST", "/api/import_template",
                                        body={"template": "show_2", "menus": False, "titles": True, "disc": True})),
        ("import template, write", req("POST", "/api/import_template", body={"template": "show_2", "write": True})),
        ("import template, unknown", req("POST", "/api/import_template", body={"template": "nope"})),
        ("delete project template", req("POST", "/api/delete_project_template", body={"template": "show_2"})),
        ("delete project template, again", req("POST", "/api/delete_project_template", body={"template": "show_2"})),
        ("user styles", req("GET", "/api/user_styles")),
        ("save style", req("POST", "/api/save_style", body={"props": {"color": "#ffffff", "size": 30,
                                                                       "x": 5}, "name": "White"})),
        ("save style, nothing", req("POST", "/api/save_style", body={"props": {"x": 1}, "name": "W"})),
        ("save style, not props", req("POST", "/api/save_style", body={"props": "x"})),
        ("apply style", req("POST", "/api/apply_style", body={"style": "white"})),
        ("apply style, unknown", req("POST", "/api/apply_style", body={"style": "nope"})),
        ("apply style, none", req("POST", "/api/apply_style", body={})),
        ("delete style", req("POST", "/api/delete_style", body={"style": "white"})),
        ("delete style, again", req("POST", "/api/delete_style", body={"style": "white"})),
        ("encode presets", req("GET", "/api/encode_presets")),
        ("save encode preset, a title", req("POST", "/api/save_encode_preset",
                                            body={"title": project["titles"][0], "name": "From t1"})),
        ("save encode preset, settings", req("POST", "/api/save_encode_preset",
                                             body={"settings": {"audio": {"codec": "ac3"}}, "name": ""})),
        ("save encode preset, bad settings", req("POST", "/api/save_encode_preset",
                                                 body={"settings": {"audio": 5}, "name": "x"})),
        ("save encode preset, no title", req("POST", "/api/save_encode_preset", body={"name": "x"})),
        ("import encode preset", req("POST", "/api/import_encode_preset", body={"text": json.dumps(
            {"oncemore_encode_preset": 1, "name": "Imported", "settings": {"audio": {"bitrate": "192k"}}})})),
        ("import encode preset, not JSON", req("POST", "/api/import_encode_preset", body={"text": "{nope"})),
        ("import encode preset, not a preset", req("POST", "/api/import_encode_preset", body={"text": "[1]"})),
        ("import encode preset, none", req("POST", "/api/import_encode_preset", body={})),
        ("import encode preset, a number", req("POST", "/api/import_encode_preset", body={"text": 5})),
        ("delete encode preset", req("POST", "/api/delete_encode_preset", body={"preset": "imported"})),
        ("delete encode preset, again", req("POST", "/api/delete_encode_preset", body={"preset": "imported"})),
        ("delete encode preset, none", req("POST", "/api/delete_encode_preset", body={})),
        ("delete encode preset, a number", req("POST", "/api/delete_encode_preset", body={"preset": 5})),
        ("encode presets, after", req("GET", "/api/encode_presets")),
        ("paste, nothing", req("POST", "/api/paste", body={"payload": {}})),
        ("paste, another version", req("POST", "/api/paste", body={"payload": {"type": "oncemore/clipboard",
                                                                               "version": 9}})),
        ("paste, source gone", req("POST", "/api/paste", body={"payload": {
            "type": "oncemore/clipboard", "version": 1, "kind": "menu", "from": folder + "/sub",
            "items": [project["menus"][0]]}})),
        ("paste, a menu, dry", req("POST", "/api/paste", body={"write": False, "payload": {
            "type": "oncemore/clipboard", "version": 1, "kind": "menu", "from": folder,
            "items": [project["menus"][0]]}})),
        ("paste, a title", req("POST", "/api/paste", body={"payload": {
            "type": "oncemore/clipboard", "version": 1, "kind": "title", "from": folder,
            "items": [project["titles"][1]]}})),
        # a chapter file on a title's frames, in the example project saved again
        ("save the example", req("PUT", "/api/project", body={"project": project})),
        ("chapter file", req("POST", "/api/chapter_file?title=t1",
                             body=b"00:00:00.000 Intro\n00:00:01.234 Two\n0:01:02.5 Three\n")),
        ("chapter file, OGM", req("POST", "/api/chapter_file?title=t1",
                                  body=b"CHAPTER01=00:00:00.000\nCHAPTER01NAME=A\nCHAPTER02=00:00:05.020\n"
                                       b"CHAPTER02NAME=\n")),
        ("chapter file, UTF-16", req("POST", "/api/chapter_file?title=t1",
                                     body="00:00:03.000 \u9054\n".encode("utf-16"))),
        ("chapter file, no title", req("POST", "/api/chapter_file?title=nope", body=b"00:00:01.000 A\n")),
        ("chapter file, not chapters", req("POST", "/api/chapter_file?title=t1", body=b"hello\n")),
        ("chapter file, empty", req("POST", "/api/chapter_file?title=t1", body=b"")),
        ("chapter file, OGM name alone", req("POST", "/api/chapter_file?title=t1", body=b"CHAPTER02NAME=x\n")),
        ("chapter file, XML", req("POST", "/api/chapter_file?title=t1", body=(
            b"<?xml version='1.0'?><Chapters><EditionEntry><ChapterAtom><ChapterTimeStart>00:00:02.000000000"
            b"</ChapterTimeStart><ChapterDisplay><ChapterString>X</ChapterString></ChapterDisplay>"
            b"</ChapterAtom></EditionEntry></Chapters>"))),
        ("chapter file, XML broken", req("POST", "/api/chapter_file?title=t1", body=b"<Chapters><a></Chapters>")),
        ("chapter file, XML no edition", req("POST", "/api/chapter_file?title=t1", body=b"<Chapters/>")),
        ("chapter file, not text", req("POST", "/api/chapter_file?title=t1", body=b"\xff\xfe\x00\xd8")),
        ("query with escapes", req("GET", "/api/stat?path=media%2Fmenu_bg.png&path=media/words.srt")),
        ("query, path empty", req("GET", "/api/stat?path=")),
    ]
    return out


def fill(data, server):
    return (data.replace(b"{token}", server.token.encode())
            .replace(b"{port}", str(server.port).encode()))


TIMES = [
    (re.compile(rb'"(mtime|time)": [0-9.e+-]+'), rb'"\1": TIME'),
    (re.compile(rb"project-\d{8}-\d{6}(-\d+)?\.json"), rb"project-STAMP.json"),
    (re.compile(rb'"created": "[0-9T:+-]+"'), rb'"created": "TIME"'),
]


def words(answer, server):
    """An answer with what differs by launch put in words: the token and
    port, Date and Server, the clock's times; Content-Length checked and
    then given as N (the times change the body's length)."""
    answer = answer.replace(server.token.encode(), b"TOKEN").replace(str(server.port).encode(), b"PORT")
    head, sep, body = answer.partition(b"\r\n\r\n")
    if not sep or not head.startswith(b"HTTP/"):
        return answer
    lines = head.split(b"\r\n")
    kept = []
    for line in lines:
        name = line.split(b":", 1)[0].lower()
        if name == b"date":
            continue
        if name == b"server":
            assert line.startswith(b"Server: oncemore/"), line
            continue
        if name == b"content-length":
            n = int(line.split(b":", 1)[1])
            if not lines[0].startswith(b"HTTP/1.0 200") or n != len(body):
                kept.append(line)           # (an error page, or HEAD: as it is)
                continue
            line = b"Content-Length: N"
        kept.append(line)
    for pattern, repl in TIMES:
        body = pattern.sub(repl, body)
    return b"\r\n".join(kept) + sep + body


@unittest.skipUnless(CARGO, "cargo is not installed")
class RustGuiParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bin = build_rust()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-gui416-")
        self.folder = os.path.join(self.tmp, "show")
        shutil.copytree(os.path.join(ROOT, "examples", "basic"), self.folder)
        media = os.path.join(self.folder, "media")
        os.makedirs(media)
        with open(os.path.join(media, "menu_bg.png"), "wb") as f:
            f.write(PNG)
        with open(os.path.join(media, "words.srt"), "wb") as f:
            f.write(SRT)
        os.makedirs(os.path.join(self.folder, "sub"))
        with open(os.path.join(self.folder, "disc.iso"), "wb") as f:
            f.write(b"\0" * 2048)
        self.outside = os.path.join(self.tmp, "outside.png")
        with open(self.outside, "wb") as f:
            f.write(PNG)
        self.pristine = os.path.join(self.tmp, "pristine")
        shutil.copytree(self.folder, self.pristine, symlinks=True)
        bare = os.path.join(self.tmp, "bin")            # (no programs: ffmpeg is not asked)
        os.makedirs(bare)
        self.env = dict(os.environ, PATH=bare, HOME=self.tmp, ONCEMORE_FONT="/nonexistent",
                        ONCEMORE_CACHE=os.path.join(self.tmp, "cache"), ONCEMORE_UPDATE_AT_START="0",
                        ONCEMORE_RUST_AS_PYTHON=f"3.{sys.version_info.minor}", PYTHONPATH=ROOT,
                        TZ="UTC")
        for k in ("ONCEMORE_FFMPEG", "ONCEMORE_FFPROBE", "ONCEMORE_GUI_STATIC"):
            self.env.pop(k, None)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def reset(self):
        # (the project folder as it was, and a config folder of nothing yet)
        shutil.rmtree(self.folder)
        shutil.rmtree(os.path.join(self.tmp, "config"), ignore_errors=True)
        # (and the libraries of templates, styles and presets under $HOME)
        for d in (".local", "Library"):
            shutil.rmtree(os.path.join(self.tmp, d), ignore_errors=True)
        shutil.copytree(self.pristine, self.folder, symlinks=True)

    def start(self, rust, config, args=()):
        env = dict(self.env, ONCEMORE_CONFIG=os.path.join(self.tmp, config))
        cmd = [self.bin] if rust else [sys.executable, "-s", "-m", "oncemore"]
        return Server(cmd + ["gui", self.folder, "--no-browser", *args], env)

    def answers(self, rust):
        self.reset()
        server = self.start(rust, "config")
        try:
            out = []
            for name, data in requests(self.folder, self.outside):
                out.append((name, words(server.raw(fill(data, server)), server)))
            return out, server.lines
        finally:
            server.close()

    def test_same_answers(self):
        py, py_lines = self.answers(False)
        rs, rs_lines = self.answers(True)
        self.assertEqual(len(py), len(rs))
        self.assertGreater(len(py), 200)
        for (name, a), (_, b) in zip(py, rs):
            if a != b:
                self.fail(f"{name}: the servers differ\n  Python: {a[:1500]!r}\n  Rust:   {b[:1500]!r}")
        # what the Mac app reads, the same words around another port and token
        norm = [[ADDRESS.sub("ADDRESS", x) for x in lines] for lines in (py_lines, rs_lines)]
        self.assertEqual(norm[0], norm[1])
        self.assertEqual(norm[0][0], f"oncemore GUI for {os.path.realpath(self.folder)}\n")
        # the answers are not all refusals
        ok = [name for name, a in py if a.startswith(b"HTTP/1.0 200")]
        self.assertGreater(len(ok), 75)

    def test_startup_options(self):
        # --port, --json and a project file for its folder, as the Python CLI
        for args in (["--json"], ["-v"]):
            servers = []
            for rust in (False, True):
                self.reset()
                env = dict(self.env, ONCEMORE_CONFIG=os.path.join(self.tmp, f"c{rust}"))
                cmd = [self.bin] if rust else [sys.executable, "-s", "-m", "oncemore"]
                cmd += ["gui", os.path.join(self.folder, "project.oncemore.json"), "--no-browser", *args]
                p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=ROOT)
                stream = p.stdout if "--json" in args else p.stderr
                lines = [stream.readline().decode()]
                if "--json" not in args:
                    lines += [stream.readline().decode(), stream.readline().decode()]
                p.kill()
                p.wait()
                p.stdout.close()
                p.stderr.close()
                servers.append([re.sub(r"127\.0\.0\.1:[0-9]+/#token=[A-Za-z0-9_-]+", "ADDRESS", x)
                                for x in lines])
            self.assertEqual(servers[0], servers[1], args)
        # a port asked for
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        server = self.start(True, "c", ["--port", str(port)])
        try:
            self.assertEqual(server.port, port)
        finally:
            server.close()
        # the CLI's refusals
        for args in (["--port"], ["--port", "x"], ["--nope"]):
            py = subprocess.run([sys.executable, "-s", "-m", "oncemore", "gui", self.folder, *args],
                                capture_output=True, env=self.env, cwd=ROOT, timeout=60)
            rs = subprocess.run([self.bin, "gui", self.folder, *args], capture_output=True, env=self.env,
                                timeout=60)
            self.assertEqual(py.returncode, rs.returncode, args)
            self.assertEqual(rs.returncode, 2, args)
            self.assertEqual(py.stderr.splitlines()[-1].split(b": ", 1)[1],
                             rs.stderr.splitlines()[-1].split(b": ", 1)[1], args)

    def test_chapter_file_times(self):
        # the chapters' times, which the words of test_same_answers hide
        # (they are "time"): kept on the same frames by both (step 9c)
        body = (b"00:00:00.000 A\n00:00:01.234 B\n0:01:02.5 C\n00:00:07.007 D\n"
                b"00:00:33.3667 E\n")
        got = []
        for rust in (False, True):
            self.reset()
            server = self.start(rust, "config")
            try:
                data = (f"POST /api/chapter_file?title=t1 HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
                        f"X-Oncemore-Token: {server.token}\r\nContent-Length: {len(body)}\r\n\r\n").encode()
                got.append(server.raw(data + body).partition(b"\r\n\r\n")[2])
            finally:
                server.close()
        self.assertEqual(got[0], got[1])
        self.assertIn(b'"time": 1.234', got[0])

    def test_unported_handlers_answer_501(self):
        # every handler of the Python server is either wired or answers 501
        names = re.findall(r"^    def api_(\w+)\(self", open(os.path.join(ROOT, "oncemore", "gui", "server.py"),
                                                              encoding="utf-8").read(), re.M)
        src = open(os.path.join(ROOT, "rust", "src", "gui", "api.rs"), encoding="utf-8").read()
        ported = set(re.findall(r'"(\w+)"', src.split("pub const PORTED", 1)[1].split("];", 1)[0]))
        missing = [n for n in names if n not in ported and n != "job"]
        self.assertGreater(len(missing), 35)
        self.reset()
        server = self.start(True, "c")
        try:
            for name in missing:
                method, _, rest = name.partition("_")
                body = b"{}"
                data = (f"{method.upper()} /api/{rest} HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
                        f"X-Oncemore-Token: {server.token}\r\nContent-Length: 2\r\n\r\n").encode() + body
                answer = server.raw(data)
                head, _, payload = answer.partition(b"\r\n\r\n")
                self.assertTrue(head.startswith(b"HTTP/1.0 501 Not Implemented\r\n"), (name, head))
                got = json.loads(payload)
                self.assertEqual(got["code"], "not_ported", name)
                self.assertEqual(got["params"], {"endpoint": f"{method.upper()} /api/{rest}"})
                self.assertIn("not ported to the Rust server", got["error"])
            # (and without the token, refused first, as every endpoint)
            answer = server.raw(f"POST /api/build HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n\r\n".encode())
            self.assertTrue(answer.startswith(b"HTTP/1.0 401 "), answer[:100])
        finally:
            server.close()

    def test_limits(self):
        # what the Python server reads without end (a body of any length) the
        # Rust one refuses: a JSON body over 64 MiB, a negative length
        self.reset()
        server = self.start(True, "c")
        try:
            for length, status in ((str(64 << 20 | 1), b"413"), ("-5", b"400")):
                data = (f"POST /api/stop HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
                        f"X-Oncemore-Token: {server.token}\r\nContent-Length: {length}\r\n\r\n{{}}").encode()
                answer = server.raw(data)
                self.assertTrue(answer.startswith(b"HTTP/1.0 " + status), answer[:200])
            # a client that stops sending is let go after 10 s (the Python
            # server keeps its thread waiting for ever)
            s = socket.create_connection(("127.0.0.1", server.port), timeout=20)
            s.sendall(b"GET / HTTP/1.1\r\n")
            t = time.monotonic()
            self.assertEqual(s.recv(100), b"")
            s.close()
            self.assertGreater(time.monotonic() - t, 9)
        finally:
            server.close()

    @unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
    def test_page_from_the_rust_server(self):
        self.reset()
        server = self.start(True, "c")
        try:
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch()
                except Exception:
                    exe = next((c for c in ("/opt/pw-browsers/chromium", os.environ.get("ONCEMORE_TEST_CHROMIUM", ""))
                                if c and os.path.isfile(c)), None)
                    if not exe:
                        raise
                    browser = p.chromium.launch(executable_path=exe)
                page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("dialog", lambda d: d.accept())
                page.goto(f"http://127.0.0.1:{server.port}/#token={server.token}")
                page.locator("#menubar > button").first.wait_for(timeout=60000)
                self.assertEqual(page.locator("#menubar > button").all_inner_texts(),
                                 ["File", "Edit", "Object", "Menu", "Timeline", "View", "Window", "Help"])
                page.locator(".nav-item[data-view=title][data-id=t2]").wait_for(timeout=60000)
                page.locator("#disc-name", has_text="SAMPLE_DISC").wait_for(timeout=60000)
                # an edit saved through PUT /api/project: delete a title
                page.click(".nav-item[data-view=title][data-id=t2]", button="right")
                page.click(".popup button.danger:has-text('Delete')")
                path = os.path.join(self.folder, "project.oncemore.json")
                end = time.time() + 30
                while time.time() < end:
                    with open(path, encoding="utf-8") as f:
                        if len(json.load(f)["titles"]) == 1:
                            break
                    time.sleep(0.2)
                with open(path, encoding="utf-8") as f:
                    self.assertEqual([t["id"] for t in json.load(f)["titles"]], ["t1"])
                # the flowchart (POST /api/graph)
                page.keyboard.press("Alt+Shift+2")
                page.locator("#center-head", has_text="Flowchart").wait_for()
                browser.close()
            self.assertEqual(errors, [])
        finally:
            server.close()


if __name__ == "__main__":
    unittest.main()
