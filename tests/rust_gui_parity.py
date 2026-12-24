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

Every handler is wired (§437): test_every_handler_is_ported goes through
them all, and RustGuiMedia compares those that read recordings, draw and
build, with ffmpeg and a font.

The existing browser tests (tests/test_gui.py and the other *_gui tests)
start the Python server in the test's own process and read its App object,
so they cannot be pointed at the Rust server; a Playwright check here opens
the page from the Rust server instead and edits the project through it.

Imported by tests/test_rust_parity.py, so it runs in CI's parity step,
which fails on any skip.
"""

import copy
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

sys.path.insert(0, ROOT)
from tests.helpers import small_image  # noqa: E402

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


def setUpModule():                              # (test_rust_parity has its own: §491)
    os.environ["ONCEMORE_AS_1_6"] = "1"


def tearDownModule():
    os.environ.pop("ONCEMORE_AS_1_6", None)


def build_rust():
    if os.environ.get("ONCEMORE_RUST_BIN"):         # (one built already: a developer's quick build)
        return os.environ["ONCEMORE_RUST_BIN"]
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


def requests(folder, outside):
    """(name, raw request) for every request, the token, port and Host
    written as {token}, {port}; the folder's paths filled in."""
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
        ("dirs, any file", req("GET", f"/api/dirs?path={folder}&files=any")),
        ("dirs, bad files", req("GET", f"/api/dirs?path={folder}&files=x")),
        ("dirs, relative", req("GET", "/api/dirs?path=media")),
        ("dirs, missing", req("GET", "/api/dirs?path=/no/such/folder")),
        ("dirs, a file", req("GET", f"/api/dirs?path={folder}/media/menu_bg.png&files=media")),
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
        # (put back by Undo, and a linked recording's link; DECISIONS §510)
        ("media remove, a link", req("POST", "/api/media_remove", body={"path": "media/" + os.path.basename(outside)})),
        ("media restore, the link", req("POST", "/api/media_restore", body={"path": "removed/" + os.path.basename(outside), "to": "media/" + os.path.basename(outside)})),
        ("media restore, name taken", req("POST", "/api/media_restore", body={"path": "removed/new picture.png", "to": "media/menu_bg.png"})),
        ("media restore, gone", req("POST", "/api/media_restore", body={"path": "removed/new picture.png", "to": "media/new picture.png"})),
        ("media restore, not removed", req("POST", "/api/media_restore", body={"path": "project.oncemore.json", "to": "media/x.png"})),
        ("media restore, out of media", req("POST", "/api/media_restore", body={"path": "removed/x.png", "to": "../x.png"})),
        ("media restore, bad", req("POST", "/api/media_restore", body={"path": 3})),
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


def full_disk(folder, free):
    """The environment in which both sides are told the disk has `free`
    bytes: $ONCEMORE_TEST_FREE_SPACE, which the Rust core reads, and a
    sitecustomize module that answers it to Python's shutil.disk_usage."""
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "sitecustomize.py"), "w") as f:
        f.write("import collections, os, shutil\n"
                "usage = collections.namedtuple('usage', 'total used free')\n"
                "shutil.disk_usage = lambda path: usage(0, 0, int(os.environ['ONCEMORE_TEST_FREE_SPACE']))\n")
    return {"ONCEMORE_TEST_FREE_SPACE": str(free), "PYTHONPATH": folder + os.pathsep + ROOT}


TIMES = [
    (re.compile(rb'"(mtime|time)": [0-9.e+-]+'), rb'"\1": TIME'),
    (re.compile(rb"project-\d{8}-\d{6}(-\d+)?\.json"), rb"project-STAMP.json"),
    (re.compile(rb'"created": "[0-9T:+-]+"'), rb'"created": "TIME"'),
]


def words(answer, server):
    """An answer with what differs by launch put in words: the token and
    port, Date and Server, the clock's times; Content-Length checked and
    then given as N (the times change the body's length)."""
    # (the port as a number of its own: a file's size may hold its digits)
    answer = re.sub(rb"(?<!\d)%d(?!\d)" % server.port, b"PORT", answer.replace(server.token.encode(), b"TOKEN"))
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
        small_image(os.path.join(self.folder, "disc.iso"))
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
        for name in ("media remove", "media remove, a link", "media restore, the link", "media restore, name taken"):
            self.assertIn(name, ok)

    def test_a_folder_that_moved(self):
        """A save when the project's folder is not there any more (§459)."""
        with open(os.path.join(self.folder, "project.oncemore.json"), encoding="utf-8") as f:
            project = json.load(f)
        got = []
        for rust in (False, True):
            self.reset()
            server = self.start(rust, "config")
            moved = self.folder + "-moved"
            try:
                os.rename(self.folder, moved)
                got.append([words(server.raw(fill(req("PUT", "/api/project", body=dict(b, project=project)), server)), server)
                            for b in ({"rev": "0" * 20}, {"force": True})])
                self.assertFalse(os.path.exists(self.folder))
            finally:
                server.close()
                if os.path.exists(moved):
                    os.rename(moved, self.folder)
        self.assertEqual(got[0], got[1])
        for a in got[0]:
            self.assertTrue(a.startswith(b"HTTP/1.0 409"), a[:300])
            self.assertIn(b"project_gone", a)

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

    def test_every_handler_is_ported(self):
        # every handler of the Python server is wired to a Rust port, none
        # answers 501 (§437), and each asks for the token first
        names = re.findall(r"^    def api_(\w+)\(self", open(os.path.join(ROOT, "oncemore", "gui", "server.py"),
                                                              encoding="utf-8").read(), re.M)
        src = open(os.path.join(ROOT, "rust", "src", "gui", "api.rs"), encoding="utf-8").read()
        ported = set(re.findall(r'"(\w+)"', src.split("pub const PORTED", 1)[1].split("];", 1)[0]))
        self.assertEqual([n for n in names if n not in ported and n != "job"], [])
        self.assertIn("pub const NOT_PORTED: [&str; 0]", src)
        self.reset()
        server = self.start(True, "c")
        try:
            for name in names:
                method, _, rest = name.partition("_")
                if name == "job":
                    method, rest = "get", "jobs/x"
                answer = server.raw(f"{method.upper()} /api/{rest} HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
                                    "\r\n".encode())
                self.assertTrue(answer.startswith(b"HTTP/1.0 401 "), (name, answer[:100]))
                if name == "post_update_check":
                    continue                    # (the network: only when a person asks)
                answer = server.raw(f"{method.upper()} /api/{rest} HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
                                    f"X-Oncemore-Token: {server.token}\r\nContent-Length: 2\r\n\r\n{{}}".encode())
                self.assertRegex(answer[:13], rb"^HTTP/1\.0 (200|4\d\d) ", (name, answer[:300]))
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


@unittest.skipUnless(CARGO, "cargo is not installed")
class RustGuiMedia(unittest.TestCase):
    """The endpoints that read recordings, draw, build and open other folders
    (step 10c, DECISIONS §437), both servers asked the same with ffmpeg and a
    font: every answer (a job's to its end, its events without the progress)
    and the files left. The programs that would show something or burn are
    stand-ins that write their arguments down; the network is a closed port."""

    ID = re.compile(r'"(job|entry|id)": "[0-9a-f]{8}"')

    @classmethod
    def setUpClass(cls):
        if shutil.which("ffmpeg") is None:
            raise unittest.SkipTest("ffmpeg is not installed")
        cls.bin = build_rust()
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-gui437-")
        cls.show, cls.template = os.path.join(cls.tmp, "show"), os.path.join(cls.tmp, "template")
        cls.tools = os.path.join(cls.tmp, "tools")
        os.makedirs(cls.tools)
        for name in ("xdg-open", "open", "growisofs", "hdiutil", "drutil"):
            with open(os.path.join(cls.tools, name), "w") as f:
                f.write(f"#!{sys.executable}\nimport os, sys\n"
                        "with open(os.environ['HOME'] + '/shown.txt', 'a') as f:\n"
                        "    print(os.path.basename(sys.argv[0]), *sys.argv[1:], file=f)\n")
            os.chmod(os.path.join(cls.tools, name), 0o755)
        env = dict(os.environ, PYTHONPATH=ROOT, HOME=cls.tmp)
        subprocess.run([sys.executable, "-m", "oncemore", "init", cls.template], check=True, capture_output=True, env=env)
        media = os.path.join(cls.template, "media")
        from tests import test_psdmenu
        with open(os.path.join(media, "design.psd"), "wb") as f:
            f.write(test_psdmenu.design())
        with open(os.path.join(media, "words.srt"), "wb") as f:
            f.write(SRT + b"\n2\n00:00:03,000 --> 00:00:04,500\n{\\an8}Top\nTwo lines\n")
        with open(os.path.join(media, "together.srt"), "wb") as f:      # (two that start together; §512)
            f.write(b"".join(b"%d\n00:00:%s --> 00:00:%s\n%s\n\n" % (i, *c) for i, c in enumerate([
                (b"01,000", b"03,000", b"{\\an8}One"), (b"01,039", b"02,000", b"Two\nOne"), (b"02,000", b"02,010", b"Three"),
                (b"04,000", b"05,000", b'<font color="#ff0000">A</font>'), (b"04,000", b"06,000", b'<font color="#ff0000">B\nB</font>'),
                (b"06,000", b"07,000", b"C"), (b"06,040", b"08,000", b"D")])))
        with open(os.path.join(media, "script.txt"), "w") as f:
            f.write("1\t00;00;01;00\t00;00;02;15\tHello\n2\t00;01;00;02\t00;01;02;00\tA\nB\n")
        small_image(os.path.join(cls.template, "disc.iso"))
        run = lambda *a: subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", *a], check=True)  # noqa: E731
        run("-f", "lavfi", "-i", "testsrc=s=64x48", "-frames:v", "1", os.path.join(media, "still.tif"))
        run("-f", "lavfi", "-i", "testsrc=s=320x240", "-frames:v", "1", os.path.join(media, "slide.png"))
        run("-f", "lavfi", "-i", "sine=440:d=20:r=48000,volume=0:enable='between(t,5,8)+between(t,12,15)'",
            "-f", "lavfi", "-i", "testsrc=s=320x240:r=30000/1001:d=20", "-map", "1:v", "-map", "0:a",
            "-c:v", "mpeg2video", "-c:a", "ac3", "-shortest", os.path.join(media, "talk.mpg"))
        cls.basic = json.load(cls.opened(os.path.join(cls.template, "project.oncemore.json")))

    @staticmethod
    def opened(path):
        import io
        with open(path, encoding="utf-8") as f:
            return io.StringIO(f.read())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def serve(self, rust, more=None):
        for d in ("show", "home", "config", "cache", "copy", "other", "new"):
            shutil.rmtree(os.path.join(self.tmp, d), ignore_errors=True)
        shutil.copytree(self.template, self.show)
        os.makedirs(os.path.join(self.tmp, "home"))
        closed = "http://127.0.0.1:9"
        env = dict(os.environ, PATH=self.tools + os.pathsep + os.environ["PATH"], HOME=os.path.join(self.tmp, "home"),
                   ONCEMORE_CONFIG=os.path.join(self.tmp, "config"), ONCEMORE_CACHE=os.path.join(self.tmp, "cache"),
                   ONCEMORE_UPDATE_AT_START="1", ONCEMORE_SEED="7", PYTHONPATH=ROOT, TZ="UTC",
                   ONCEMORE_RUST_AS_PYTHON=f"3.{sys.version_info.minor}", HTTPS_PROXY=closed, https_proxy=closed)
        env.pop("ONCEMORE_GUI_STATIC", None)
        env.update(more or {})
        cmd = [self.bin] if rust else [sys.executable, "-s", "-m", "oncemore"]
        return Server(cmd + ["gui", self.show, "--no-browser"], env)

    def ask(self, server, method, path, body=None, extra=""):
        data = b"" if body is None else json.dumps(body).encode()
        return server.raw((f"{method} /api/{path} HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n{extra}"
                           f"X-Oncemore-Token: {server.token}\r\nContent-Length: {len(data)}\r\n\r\n").encode() + data,
                          timeout=600)

    def said(self, server, answer):
        """The answer with what differs by run put in words."""
        text = words(answer, server)
        head, _, body = text.partition(b"\r\n\r\n")
        if b"application/json" not in head:
            return text
        body = self.ID.sub(r'"\1": "ID"', body.decode())
        body = re.sub(r" @ 0x[0-9a-f]+\]", " @ AT]", body)       # (where ffmpeg put it in memory)
        body = re.sub(r'"output": "Traceback[^"\\]*(?:\\.[^"\\]*)*"', '"output": "TRACE"', body)
        return head + b"\r\n\r\n" + body.encode()

    def job(self, server, path, body, poll=None):
        """A job started and waited for: its first answer and its last state."""
        first = self.ask(server, "POST", path, body)
        got = json.loads(first.partition(b"\r\n\r\n")[2])
        if "job" not in got:
            return self.said(server, first)
        return self.said(server, first), self.finished(server, got["job"])

    def finished(self, server, job):
        end = time.monotonic() + 600
        while True:
            st = json.loads(self.ask(server, "GET", f"jobs/{job}").partition(b"\r\n\r\n")[2])
            if st["done"]:
                break
            self.assertLess(time.monotonic(), end, st)
            time.sleep(0.05)
        self.assertGreaterEqual(st["elapsed"], 0)
        events = [{k: v for k, v in e.items() if k not in ("time", "output")}
                  for e in st["events"] if e["event"] != "progress"]
        text = json.dumps({"ok": st["ok"], "cancelled": st["cancelled"], "kind": st["kind"],
                           "remaining": st["remaining"], "events": events})
        return re.sub(r'(sha256": ")[0-9a-f]{64}', r"\1SHA", text)

    def both(self, talk, more=None):
        """talk(server, note) with each server; what it noted, and the files
        left in the folder, are the same. Python's notes."""
        got = []
        for rust in (False, True):
            server = self.serve(rust, more)
            notes = []
            try:
                talk(server, lambda name, x: notes.append((name, x)))
            finally:
                server.close()
            files = {}
            for top in ("show", "copy", "other", "new"):
                top = os.path.join(self.tmp, top)
                for d, _, names in os.walk(top):
                    for n in names:
                        full = os.path.join(d, n)
                        if n.endswith((".log", ".xlsx")) or ".oncemore-backup" in d:
                            continue
                        with open(full, "rb") as f:
                            data = f.read()
                        rel = os.path.relpath(full, self.tmp)
                        # (an image holds its time, a Matroska file a random id)
                        files[rel] = ("image" if n.endswith(".iso") or n == "manifest.json"
                                      else len(data) if n.endswith(".mkv") else data)
            shown = os.path.join(self.tmp, "home", "shown.txt")
            # (the opener is not waited for: two of them may write in either order)
            files["shown"] = "".join(sorted(self.opened(shown))) if os.path.exists(shown) else ""
            got.append((notes, files))
        (a, fa), (b, fb) = got
        self.assertEqual([n for n, _ in a], [n for n, _ in b])
        differ = [f"{n}\n  Python: {str(x)[:1500]}\n  Rust:   {str(y)[:1500]}" for (n, x), (_, y) in zip(a, b) if x != y]
        self.assertEqual(differ, [], "\n" + "\n".join(differ))
        self.assertEqual(sorted(fa), sorted(fb))
        self.assertEqual([n for n in fa if fa[n] != fb[n]], [])
        return dict(a), fa

    def talk_of(self, asked):
        """A talk of (name, method, path, body[, headers]) requests."""
        def talk(server, note):
            for name, *x in asked:
                note(name, self.said(server, self.ask(server, *x)))
        return talk

    def projects(self):
        """The sample with a title of clips, a slideshow and a button over
        the picture beside its own."""
        p = json.loads(json.dumps(self.basic))
        src = p["titles"][0]["source"]
        p["titles"] += [
            {"id": "cut", "clips": [{"source": src, "out": 3}, {"source": "media/talk.mpg", "in": 1, "out": 4}]},
            {"id": "slides", "slideshow": {"slides": [{"image": "media/slide.png", "duration": 2},
                                                      {"image": "media/slide.png", "duration": 1.5}],
                                           "transition_duration": 0.5}},
            {"id": "talk", "source": "media/talk.mpg", "end_action": "stop",
             "buttons": [{"id": "b1", "start": 1, "end": 9, "x": 80, "y": 80, "width": 200, "height": 60,
                          "action": "title:cut"}]}]
        return p

    def test_pictures_and_checks(self):
        p = self.projects()
        src, menu = p["titles"][0]["source"], p["menus"][0]["id"]
        get = lambda name, path, extra="": (name, "GET", path, None, extra)  # noqa: E731
        post = lambda name, path, body: (name, "POST", path, body)           # noqa: E731
        broken = json.loads(json.dumps(p))
        broken["disc"]["rom_files"] = ["none"]
        broken["titles"][0].update({"in": 1, "audio_tracks": [{}]})
        for t in broken["titles"][-3:-1]:
            t.update(end_action="title:gone", subtitles=[{"file": "media/none.srt"}])
        # a slideshow nobody rendered yet as a button's picture, and a title's pop-up menu on a Blu-ray (§513)
        slides = dict(p, menus=p["menus"] + [{"id": "pics", "buttons": [
            {"id": f"s{i}", "label": "X", "x": 60 + 200 * i, "y": 300, "action": "title:slides",
             "thumbnail": {"x": 60 + 200 * i, "y": 60, "w": 160, "h": 90, **t}}
            for i, t in enumerate(({}, {"time": 1.8, "mask": "rounded"}, {"time": 99}))]}])
        bluray = json.loads(json.dumps(p))
        bluray["disc"]["format"], bluray["titles"][0]["remote_menu"] = "bluray", menu
        bluray["titles"][-1].pop("buttons")
        asked = [
            get("state", "state"),
            get("probe", f"probe?path={src}"), get("probe again", f"probe?path={src}"),
            get("probe, none", "probe?path=media/none.mp4"), get("probe, no path", "probe"),
            get("probe, not a recording", "probe?path=project.oncemore.json"),
            get("frame", f"frame?path={src}&t=2.5&w=200"), get("frame, past the end", f"frame?path={src}&t=9999"),
            get("frame, sound alone", "frame?path=media/words.srt"), get("frame, bad time", f"frame?path={src}&t=x"),
            get("frame, bad width", f"frame?path={src}&w=1.5"),
            get("adjusted", f"adjusted?path={src}&t=1&w=160&crop=0.1,0.1,0.5,0.5&b=0.2&c=1.5&s=0.5"),
            get("adjusted, picture", "adjusted?path=media/slide.png&w=100"),
            get("adjusted, bad crop", "adjusted?path=media/slide.png&crop=1,2"),
            get("adjusted, long crop", "adjusted?path=media/slide.png&crop=0,0,1,1,1"),
            get("waveform", "waveform?path=media/talk.mpg&w=300&h=50"),
            get("waveform, no such stream", "waveform?path=media/talk.mpg&s=7"),
            get("waveform, a picture", "waveform?path=media/slide.png"),
            get("TIFF as PNG", "file?path=media/still.tif"),
            get("faces", "font_faces"), get("faces, not a font", "font_faces?path=media/slide.png"),
            get("faces, none", "font_faces?path=media/none.ttf"),
            get("subtitles", "subtitles?path=media/words.srt"),
            get("subtitles, together", "subtitles?path=media/together.srt"),
            get("subtitles, offset", "subtitles?path=media/words.srt&offset=1.5"),
            get("subtitles, timecode", "subtitles?path=media/script.txt&offset=00;00;01;00"),
            get("subtitles, script", "subtitles?path=media/script.txt"),
            get("subtitles, bad offset", "subtitles?path=media/words.srt&offset=x"),
            get("subtitles, a picture", "subtitles?path=media/slide.png"),
            get("subtitles, none", "subtitles?path=media/none.srt"),
            ("write subtitles", "PUT", "subtitles?path=media/words.srt", {"cues": [
                {"start": 5, "end": 6.25, "text": "Later\n\nline", "color": "#ff0000"},
                {"start": 1, "end": 2, "text": "First", "position": "top"}, {"start": 3, "end": 3, "text": "x"}]}),
            ("write subtitles again", "PUT", "subtitles?path=media/words.srt", {"cues": []}),
            ("write subtitles, a new file", "PUT", "subtitles?path=media/new/a.srt",
             {"cues": [{"start": 0, "end": 1.0004, "text": "\u3042"}]}),
            ("write subtitles, no time", "PUT", "subtitles?path=media/b.srt", {"cues": [{"start": 0, "text": "x"}]}),
            ("write subtitles, not a cue", "PUT", "subtitles?path=media/b.srt", {"cues": [3]}),
            ("write subtitles, not a list", "PUT", "subtitles?path=media/b.srt", {"cues": 3}),
            ("write subtitles, a script", "PUT", "subtitles?path=media/script.txt", {"cues": []}),
            post("menu check", "menu_check", {}), post("validate", "validate", {}),
            post("validate, mp4", "validate", {"format": "mp4"}), post("validate, Blu-ray", "validate", {"format": "bluray"}),
            post("validate, bad format", "validate", {"format": "vhs"}),
            post("stop first", "stop", {"stop_id": "early"}), post("validate, stopped", "validate", {"stop_id": "early"}),
            post("validate, not stopped twice", "validate", {"stop_id": "early"}),
            post("split", "split_disc", {}), post("split, bad texts", "split_disc", {"texts": [1]}),
            post("scenes", "scenes", {"path": src, "sensitivity": "high", "min_gap": 1}),
            post("scenes, a part", "scenes", {"path": src, "threshold": 0.2, "min_gap": 0, "start": 1, "end": 20}),
            post("scenes, bad", "scenes", {"path": src, "sensitivity": "x"}),
            post("scenes, bad end", "scenes", {"path": src, "end": "x"}),
            post("scenes, none", "scenes", {"path": "media/none.mp4"}),
            post("sound levels", "sound_levels", {"path": src}), post("sound levels again", "sound_levels", {"path": src, "stream": 0}),
            post("sound levels, bad stream", "sound_levels", {"path": src, "stream": "0"}),
            post("sound levels, no such stream", "sound_levels", {"path": src, "stream": 9}),
            post("sound levels, none", "sound_levels", {"path": "media/none.mp4"}),
            post("preview", "preview", {"menu": menu}),
            post("preview, page's project", "preview", {"menu": menu, "project": p, "state": "select", "outline": True}),
            post("preview, every", "preview", {"menu": menu, "every": True}),
            post("preview, no menu", "preview", {"menu": "nope"}), post("preview, none asked", "preview", {}),
            post("routing", "routing", {"menu": menu}), post("routing, no menu", "routing", {"menu": "nope"}),
            post("simulator's menu", "sim_menu", {"menu": menu}),
            post("simulator's menu again", "sim_menu", {"menu": menu, "project": p}),
            post("simulator's menu, a slideshow", "sim_menu", {"menu": "pics", "project": slides}),
            post("preview, a slideshow", "preview", {"menu": "pics", "project": slides}),
            post("simulator's menu, a pop-up", "sim_menu", {"menu": menu, "project": bluray}),
            post("graph with clips", "graph", {"project": p}),
            post("clips", "clips", {"project": p, "title": "cut"}), post("clips, not", "clips", {"project": p, "title": "talk"}),
            post("clips, no title", "clips", {"project": p}),
            # (a fault elsewhere does not take a title's picture away, its own does; §512)
            post("clips, faults elsewhere", "clips", {"project": broken, "title": "cut"}),
            post("slideshow, faults elsewhere", "slideshow", {"project": broken, "title": "slides"}),
            post("clips, one missing", "clips", {"project": dict(p, titles=[{"id": "cut", "clips": [{"source": src}, {"source": "media/none.mp4"}]}]),
                                                 "title": "cut"}),
            post("clips, not a project", "clips", {"project": dict(p, titles=[1]), "title": "cut"}),
            post("slideshow", "slideshow", {"project": p, "title": "slides"}),
            post("slideshow, not", "slideshow", {"title": "nope"}),
            post("join", "join", {"paths": [src, "media/talk.mpg", src]}), post("join, one", "join", {"paths": [src]}),
            post("join, none", "join", {"paths": [src, "media/none.mp4"]}), post("join, bad", "join", {"paths": "x"}),
            post("import a design", "import_psd", {"path": "media/design.psd", "menu": "art"}),
            post("import a design, bad id", "import_psd", {"path": "media/design.psd", "menu": "a b"}),
            post("import a design, a picture", "import_psd", {"path": "media/slide.png", "menu": "art"}),
            post("encode status", "encode_status", {"project": p}),
            post("encode status, another folder", "encode_status", {"dir": "/"}),
            post("copy check, a DVD", "copy_check", {"project": p, "title": p["titles"][0]["id"]}),
            post("copy check, no title", "copy_check", {"project": p, "title": "x"}),
            *[post(f"copy check, {x['id']}", "copy_check",
                   {"project": dict(p, disc=dict(p["disc"], format="bluray")), "title": x["id"]}) for x in p["titles"]],
        ]
        out, _ = self.both(self.talk_of(asked))
        ok = [n for n, a in out.items() if a.startswith(b"HTTP/1.0 200")]
        for name in ("probe", "frame", "frame, past the end", "adjusted", "waveform", "TIFF as PNG", "faces", "subtitles",
                     "write subtitles", "menu check", "validate", "scenes", "preview", "routing", "simulator's menu",
                     "simulator's menu, a slideshow", "preview, a slideshow", "simulator's menu, a pop-up",
                     "graph with clips", "clips", "clips, faults elsewhere", "slideshow", "slideshow, faults elsewhere",
                     "subtitles, together", "join", "import a design", "encode status"):
            self.assertIn(name, ok, out[name][:600])

    def test_simulator_and_names(self):
        p = self.projects()
        menu = p["menus"][0]["id"]

        def talk(server, note):
            state = None
            for key in (None, "enter", "next", "seek:2.5", "menu", "down", "enter", "select:nope", "nope"):
                body = {"project": p}
                if state:
                    body.update(state=state, key=key)
                a = self.ask(server, "POST", "sim", body)
                note(f"sim {key}", self.said(server, a))
                state = json.loads(a.partition(b"\r\n\r\n")[2]).get("state", state)
            note("sim, from a menu", self.said(server, self.ask(server, "POST", "sim", {"from_menu": menu})))
            on = dict(state, domain="title", title="talk", chapter=1)
            for t in (0, 2, 12.5):
                note(f"sim, buttons at {t}", self.said(server, self.ask(server, "POST", "sim",
                                                                       {"project": p, "state": dict(on, time=t)})))
            on["title"] = "slides"          # (not rendered: picture by picture; fitted to its sound; §513)
            for name, more in (("", {}), (", fitted", {"audio": "media/talk.mpg", "fit_to_audio": True}),
                               (", its sound gone", {"audio": "media/none.wav", "fit_to_audio": True})):
                shown = copy.deepcopy(p)
                next(t for t in shown["titles"] if t["id"] == "slides")["slideshow"].update(more)
                for t in (0, 1.6, 9):
                    note(f"sim, slides at {t}{name}", self.said(server, self.ask(server, "POST", "sim",
                                                                                {"project": shown, "state": dict(on, time=t)})))
            for bad in (dict(on, title="gone"), [1], {"x": 1}):
                note(f"sim, {bad}"[:40], self.said(server, self.ask(server, "POST", "sim", {"state": bad})))
            names = {"project": p, "title": "talk", "names": ["One", " Two ", "Three", ""], "silence": 2}
            for name, more in (("plan", {}), ("plan, no menu", {"no_menu": True}),
                               ("plan, options", {"menu_options": {"heading": "SONGS"}, "edge": 2, "menu_id": "songs"}),
                               ("plan, too few", {"silence": 19}), ("plan, no names", {"names": []}),
                               ("plan, clips", {"title": "cut"}), ("plan, no title", {"title": "x"}),
                               ("plan, preroll", {"preroll": -1}), ("plan, marker", {"marker": "media/none.wav"}),
                               ("plan, at", {"marker_at": "x"}), ("plan, from", {"marker_from": " "}),
                               ("plan, no attack", {"no_attack": [True]}), ("plan, first", {"first_at_play": 1})):
                note(name, self.said(server, self.ask(server, "POST", "chapters_plan", dict(names, **more))))
            made = json.loads(self.ask(server, "POST", "chapters_plan", names).partition(b"\r\n\r\n")[2])
            note("rename", self.said(server, self.ask(server, "POST", "chapter_rename", {
                "project": made["project"], "title": "talk", "chapter": 2, "old": "Two", "name": "A much longer name"})))
            pictured = copy.deepcopy(made["project"])
            pictured["menus"].append({"id": "pics", "buttons": [
                {"id": f"p{i}", "label": x, "x": 60 + 200 * i, "y": 100, "size": 20, "action": f"chapter:talk:{n}",
                 "thumbnail": {"x": 60 + 200 * i, "y": 40, "w": 160, "h": 90}}
                for i, (n, x) in enumerate(((2, "T\nwo"), (2, "Two"), (3, "Thr...")))]})
            for name, k, old, new, more in (
                    ("words", 2, "Two", "A much longer name than there is room for under one picture", {}),
                    ("broken", 2, "Two", "02 Two", {"broken": "02\nTwo"}), ("one word", 2, "Two", "とても長い題名のチャプターでございます、本当に", {}),
                    ("cut", 3, "Three", "III", {}), ("not it", 2, "Three", "III", {})):
                note(f"rename, pictures: {name}", self.said(server, self.ask(server, "POST", "chapter_rename", dict(
                    {"project": pictured, "title": "talk", "chapter": k, "old": old, "name": new}, **more))))
            note("rename, none", self.said(server, self.ask(server, "POST", "chapter_rename", {"title": "nope"})))
            again = copy.deepcopy(made["project"])
            chs = next(t for t in again["titles"] if t["id"] == "talk")["chapters"]
            del chs[1]
            chs += [{"time": 18.5}, {"time": 19, "name": "Four\nmore"}]
            for name, more in (("remade", {}), ("remade, options", {"menu_options": {"label_format": "{name}", "per_page": 2}}),
                               ("remade, no title", {"title": "x"}), ("remade, bad option", {"menu_options": {"per_page": 99}})):
                note(name, self.said(server, self.ask(server, "POST", "names_menu_remake", dict({"project": again, "title": "talk"}, **more))))
            note("remade, no menu", self.said(server, self.ask(server, "POST", "names_menu_remake", {"project": dict(again, menus=[]), "title": "talk"})))
            note("names preview", self.said(server, self.ask(server, "POST", "names_menu_preview", names)))
            note("names preview, none", self.said(server, self.ask(server, "POST", "names_menu_preview", {"title": "x"})))

        out, _ = self.both(talk)
        for name in ("sim None", "sim enter", "sim, from a menu", "sim, buttons at 2", "plan", "plan, options", "rename",
                     "names preview"):
            self.assertTrue(out[name].startswith(b"HTTP/1.0 200"), (name, out[name][:600]))
        self.assertIn(b'"rect"', out["sim, buttons at 2"])

    def test_builds_and_queue(self):
        p = self.projects()

        def queue(server, note, name):
            end = time.monotonic() + 600
            while True:
                a = self.ask(server, "GET", "queue")
                got = json.loads(a.partition(b"\r\n\r\n")[2])["queue"]
                if not any(e["state"] in ("waiting", "running") for e in got):
                    break
                self.assertLess(time.monotonic(), end)
                time.sleep(0.05)
            note(name, re.sub(r'"elapsed": [0-9.]+', '"elapsed": N', self.said(server, a).decode()))

        def talk(server, note):
            plain = lambda name, *x: note(name, self.said(server, self.ask(server, *x)))    # noqa: E731
            plain("save", "PUT", "project", {"project": p})
            for name, path, body in (
                    ("slideshows", "slideshows", {}), ("slideshows again", "slideshows", {"titles": ["slides"]}),
                    ("slideshows, none such", "slideshows", {"titles": ["talk"]}),
                    ("slideshows, bad", "slideshows", {"titles": "x"}),
                    ("transcode", "transcode", {"titles": ["cut"], "fast": True}),
                    ("transcode, all", "transcode", {"fast": True}), ("transcode, bad", "transcode", {"titles": [1]}),
                    ("image", "build", {"fast": True}), ("folder", "build", {"kind": "folder", "fast": True, "no_cache": True}),
                    ("web", "build", {"format": "web", "fast": True}),
                    ("mp4 in one", "build", {"format": "mp4", "fast": True, "joined": True}),
                    ("at a time gone by", "build", {"fast": True, "at": "2020-01-01 00:00"}),
                    ("at no time", "build", {"at": "never"}), ("at a number", "build", {"at": 5}),
                    ("bad kind", "build", {"kind": "tape"}), ("bad format", "build", {"format": "vhs"}),
                    ("bad device", "build", {"kind": "disc", "device": 5}),
                    ("burn", "burn_image", {"path": "disc.iso", "device": "/dev/sr9", "copies": 1, "target": 3}),
                    ("burn, a test", "burn_image", {"path": "disc.iso", "device": "/dev/sr9", "test": True}),
                    ("burn, bad speed", "burn_image", {"path": "disc.iso", "speed": "fast"}),
                    ("burn, bad copies", "burn_image", {"path": "disc.iso", "copies": True}),
                    ("burn, none", "burn_image", {"path": "none.iso"})):
                note(name, self.job(server, path, body))
            plain("encode status after", "POST", "encode_status", {"fast": True})
            plain("the image", "GET", "disc_image?path=output/none.iso")
            plain("reveal", "POST", "reveal", {"path": "output"})
            plain("reveal, none", "POST", "reveal", {"path": "none"})
            plain("open", "POST", "open", {"path": "media/design.psd"})
            plain("open, none", "POST", "open", {"path": "media/none.psd"})
            # the queue: this project, one that fails, a refusal
            broken = os.path.join(self.tmp, "other")
            os.makedirs(broken)
            with open(os.path.join(broken, "project.oncemore.json"), "w") as f:
                json.dump({"version": 1, "disc": {"label": "B", "standard": "NTSC", "aspect": "4:3"},
                           "titles": [{"id": "t", "source": "none.mpg"}]}, f)
            for name, body in (("add", {"fast": True, "kind": "folder"}), ("add another", {"path": broken}),
                               ("add none", {"path": self.tmp}), ("add a burn", {"kind": "disc"}),
                               ("add a tape", {"kind": "tape"}), ("add a format", {"format": 5})):
                a = self.said(server, self.ask(server, "POST", "queue", body)).decode()
                # (how far the first has come is the clock's)
                note(name, re.sub(r'"step": (null|\{[^}]*\}), .*?"cancelling"', '"cancelling"', a))
            queue(server, note, "queue done")
            # a build stopped, and one started while it runs
            self.ask(server, "PUT", "settings", {"low_priority": True})
            a = json.loads(self.ask(server, "POST", "build", {"kind": "folder", "no_cache": True}).partition(b"\r\n\r\n")[2])
            end = time.monotonic() + 300
            while b'"step": "encode"' not in self.ask(server, "GET", f"jobs/{a['job']}"):
                self.assertLess(time.monotonic(), end)
                time.sleep(0.02)
            plain("while one runs", "POST", "build", {})
            plain("switch while one runs", "POST", "switch", {"path": self.template})
            plain("cancel", "POST", "job/cancel", {})
            stopped = json.loads(self.finished(server, a["job"]))
            note("stopped", (stopped["ok"], stopped["cancelled"], stopped["events"][-1]))

        out, files = self.both(talk)
        for name in ("slideshows", "transcode", "image", "folder", "web", "mp4 in one", "burn"):
            self.assertIn('"ok": true', out[name][1], (name, out[name]))
        self.assertIn('"state": "done"', out["queue done"])
        self.assertIn('"state": "failed"', out["queue done"])
        self.assertEqual(out["stopped"][:2], (False, True))
        mac = sys.platform == "darwin"
        self.assertIn("hdiutil" if mac else "growisofs", files["shown"])
        self.assertIn("open" if mac else "xdg-open", files["shown"])

    def test_folders_and_exports(self):
        p = self.projects()
        src, menu = p["titles"][0]["source"], p["menus"][0]["id"]
        new, copy = os.path.join(self.tmp, "new"), os.path.join(self.tmp, "copy")
        disc = os.path.join(self.tmp, "disc")
        subprocess.run([sys.executable, "-m", "oncemore", "build", self.template, "-o", disc, "--fast"], check=True,
                       capture_output=True, env=dict(os.environ, PYTHONPATH=ROOT, HOME=self.tmp))
        ex = lambda name, **b: (name, "POST", "export", b)                 # noqa: E731
        post = lambda name, path, body: (name, "POST", path, body)         # noqa: E731
        asked = [
            ex("frame", kind="frame", path=src, t=1.25), ex("frame again", kind="frame", path=src, t=1.25),
            ex("frame, bad", kind="frame", path=src, t="x"), ex("menu", kind="menu", menu=menu),
            ex("menu, select", kind="menu", menu=menu, state="select"), ex("menu, none", kind="menu", menu="nope"),
            ex("menu, bad state", kind="menu", menu=menu, state="x"),
            ex("subtitles", kind="subtitles", path="media/words.srt"),
            ex("subtitles, script", kind="subtitles", path="media/words.srt", format="script", offset="0.5"),
            ex("chapters", kind="chapters", title=p["titles"][0]["id"],
               chapters=[{"time": 0, "name": "A"}, {"time": "00:00:02.5"}]),
            ex("chapters, xml", kind="chapters", title="talk", project=p, format="xml", chapters=[{"time": 1, "name": "B"}]),
            ex("chapters, ogm", kind="chapters", title="talk", project=p, format="ogm", chapters=[{"time": 1}]),
            ex("chapters, bad", kind="chapters", title="talk", project=p, format="doc", chapters=[]),
            ex("names", kind="names_template"), ex("jacket", kind="jacket", case="bluray", paper="letter"),
            ex("label", kind="label"), ex("label, bad paper", kind="label", paper="b5"),
            ex("encode preset, none", kind="encode_preset", preset="nope"), ex("bad kind", kind="x"),
            post("save preset", "save_encode_preset", {"name": "Fast one", "settings": {"video_bitrate": "4000k"}}),
            ex("encode preset", kind="encode_preset", preset="fast_one"),
            ("drives", "GET", "drives", None), ("disc image", "GET", "disc_image?path=disc.iso", None),
            ("disc image, none", "GET", "disc_image", None),
            ("disc titles", "GET", "disc_titles?path=" + disc, None),
            ("disc titles, none", "GET", "disc_titles?path=/no/such", None),
            ("disc titles, not a disc", "GET", "disc_titles?path=" + self.template, None),
            post("import a disc", "import_disc", {"path": disc, "titles": [1]}),
            post("import a disc, bad", "import_disc", {"path": disc, "titles": ["1"]}),
            post("switch, none", "switch", {"path": new}), post("switch, no path", "switch", {}),
            post("switch", "switch", {"path": new, "create": True}),
            post("new, sample", "new", {"sample": True, "format": "bluray", "standard": "PAL"}),
            post("new, test disc", "new", {"sample": "testdisc", "force": True}),
            post("save template", "save_project_template", {"name": "Mine"}),
            post("new, template", "new", {"template": "mine", "label": " This year ", "force": True}),
            post("new, template for another disc", "new", {"template": "mine", "force": True, "standard": "NTSC", "aspect": "4:3", "format": "dvd"}),
            post("new, template, bad standard", "new", {"template": "mine", "force": True, "standard": "SECAM"}),
            post("back", "switch", {"path": self.show}), ("recent", "GET", "recent", None),
            post("save as, inside", "save_as", {"path": self.show + "/x"}), post("save as, full", "save_as", {"path": new}),
            post("save as", "save_as", {"path": copy, "project": p}), ("recent after", "GET", "recent", None),
            ("state after", "GET", "state", None),
            post("download, nothing", "update_download", {}), post("check at start", "update_start_check", {}),
            post("check at start again", "update_start_check", {}), ("update status", "GET", "update_status", None),
        ]
        out, files = self.both(self.talk_of(asked))
        ok = [n for n, a in out.items() if a.startswith(b"HTTP/1.0 200")]
        for name in ("frame", "menu", "subtitles, script", "chapters", "chapters, xml", "names", "jacket", "label",
                     "encode preset", "drives", "disc titles", "import a disc", "switch", "new, sample", "new, test disc",
                     "new, template", "new, template for another disc", "save as"):
            self.assertIn(name, ok, out[name][:600])
        self.assertIn(b'"failed": true', out["check at start"])
        self.assertIn(b'"why": "launch"', out["check at start again"])
        self.assertIn("copy/project.oncemore.json", files)

    def test_no_free_space(self):
        # an upload and a build refused before anything is written, with the
        # amounts, by a disk said to be full (§439)
        def upload(server, size, body):
            return server.raw((f"POST /api/upload?name=clip.mp4 HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
                               f"X-Oncemore-Token: {server.token}\r\nContent-Length: {size}\r\n\r\n").encode() + body,
                              timeout=60)

        def talk(server, note):
            note("upload", self.said(server, upload(server, 5000, b"x" * 5000)))
            note("upload that fits", self.said(server, upload(server, 900, b"x" * 900)))
            note("build", self.job(server, "build", {"kind": "iso", "fast": True}))
            note("transcode", self.job(server, "transcode", {"fast": True}))
            note("again", self.said(server, upload(server, 1001, b"x" * 1001)))

        out, files = self.both(talk, full_disk(os.path.join(self.tmp, "full"), 1000))
        self.assertIn(b" 422 ", out["upload"][:20])
        self.assertIn(b'"problem": "no_space", "needed": 5000, "free": 1000', out["upload"])
        self.assertIn(b" 200 ", out["upload that fits"][:20])
        for name in ("build", "transcode"):
            self.assertIn('"problem": "no_space"', out[name][1])
        self.assertEqual([f for f in files if f.endswith((".iso", ".part"))], ["show/disc.iso"])

    def test_more_than_the_disk(self):
        # the disk itself asked: an upload of a million gigabytes
        def talk(server, note):
            a = b"".join(self.huge(server))
            note("upload", re.sub(rb'"free": \d+', b'"free": N', re.sub(rb"and [0-9.]+ GB is free", b"and N is free",
                                  re.sub(rb"Content-Length: \d+", b"Content-Length: N", self.said(server, a)))))

        out, _ = self.both(talk)
        self.assertIn(b"need about 1000000.0 GB on the disk of", out["upload"])
        self.assertIn(b'"problem": "no_space", "needed": 1000000000000000, "free": N', out["upload"])

    @staticmethod
    def huge(server):
        with socket.create_connection(("127.0.0.1", server.port), timeout=60) as s:
            s.sendall((f"POST /api/upload?name=clip.mp4 HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
                       f"X-Oncemore-Token: {server.token}\r\nContent-Length: {10 ** 15}\r\n\r\nabc").encode())
            s.shutdown(socket.SHUT_WR)
            while chunk := s.recv(65536):
                yield chunk

    def test_playback_previews(self):
        def talk(server, note):
            note("sound", self.said(server, self.ask(server, "POST", "proxy?path=media/words.srt")))
            note("bad format", self.said(server, self.ask(server, "POST", "proxy?path=media/talk.mpg&format=avi")))
            note("not made", self.said(server, self.ask(server, "GET", "proxy?path=media/talk.mpg")).split(b"\r\n")[0])
            for fmt in ("mp4", "webm"):
                end = time.monotonic() + 300
                while True:
                    a = self.ask(server, "POST", f"proxy?path=media/talk.mpg&format={fmt}")
                    if json.loads(a.partition(b"\r\n\r\n")[2])["state"] != "running":
                        break
                    self.assertLess(time.monotonic(), end)
                    time.sleep(0.05)
                note(fmt, self.said(server, a))
            path = "proxy?path=media/talk.mpg"
            whole = self.ask(server, "GET", path).partition(b"\r\n\r\n")[2]
            for asked in ("", "bytes=0-99", "bytes=100-", "bytes=-50", "bytes=5-2", "bytes=99999999-", "bytes=-", "x"):
                a = self.ask(server, "GET", path, None, f"Range: {asked}\r\n")
                head, _, body = a.partition(b"\r\n\r\n")
                size = str(len(whole)).encode()
                note(f"range {asked}", (self.said(server, head + b"\r\n\r\n").replace(size, b"SIZE")
                                        .replace(str(len(whole) - 1).encode(), b"LAST")
                                        .replace(str(len(whole) - 50).encode(), b"FROM")
                                        .replace(str(len(whole) - 100).encode(), b"REST"), body in whole))
            head = self.ask(server, "HEAD", path).partition(b"\r\n\r\n")
            note("head", (head[0].split(b"\r\n")[0], head[2]))

        out, _ = self.both(talk)
        self.assertIn(b'"ready"', out["mp4"])
        self.assertIn(b" 206 ", out["range bytes=0-99"][0])
        self.assertIn(b" 416 ", out["range bytes=5-2"][0])
