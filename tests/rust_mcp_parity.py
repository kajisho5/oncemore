"""The Rust port of the MCP server (rust/src/mcp.rs, DECISIONS §422)
against oncemore/mcp.py.

Both servers are run as an AI application runs them, `oncemore mcp --root
<folder>` on stdio (`python -m oncemore` and `oncemore-core cli-as` this
Python), and fed the same sessions of JSON-RPC lines. A session runs in a
folder made afresh, at the same path, from one template (the projects of
tests/rust_parity_cmdline.workspace: examples, the parity tests'
projects, presets', 30 of the recorded corpus, invalid and broken ones,
and a made-up menu font). Compared byte for byte: every line the server
writes on stdout, its exit status, and every file it leaves (the backups'
names, which hold the clock's time, put in words).

The sessions: the protocol (both eras, versions right, wrong and missing,
notifications, responses, invalid requests, JSON that is broken, too
deep, not UTF-8, ids of every type, line ends "\\r\\n" and "\\r"), the
tool list, every tool's argument checks, the folders it may not use, and
the ported tools on every project (read, validate without media, simulate,
convert a chapter menu, write, edit, import media, create). Those that
run programs (validate with its media, preview_menu, build, doctor, ...) are
compared with ffmpeg in test_media_tools (DECISIONS §437).

Imported by tests/test_rust_parity.py, so it runs in CI's parity step,
which fails on any skip.
"""

import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from tests.rust_gui_parity import CARGO, build_rust, full_disk, setUpModule, tearDownModule  # noqa: F401 (§491)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODERN = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
          "io.modelcontextprotocol/clientCapabilities": {}}
KEYS = ["down", "up", "left", "right", "enter", "menu", "title", "next", "prev", "play", "end",
        "timeout", "return", "angle", "1", "2", "seek:5", "select:b1", "bogus"]
LIMIT = {11: 988, 12: 9994}.get(sys.version_info.minor, 9995)


class Session:
    """The lines of one session: messages made JSON, or raw bytes."""

    def __init__(self, name, legacy=None):
        self.name, self.lines, self.n = name, [], 0
        self.modern = legacy is None
        if legacy:
            self.raw({"jsonrpc": "2.0", "id": 0, "method": "initialize",
                      "params": {"protocolVersion": legacy, "capabilities": {}}})
            self.raw({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def raw(self, msg):
        self.lines.append(msg if isinstance(msg, bytes) else
                          (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))

    def rpc(self, method, params=None):
        self.n += 1
        params = dict(params or {})
        if self.modern:
            params["_meta"] = MODERN
        self.raw({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})

    def call(self, name, **args):
        self.rpc("tools/call", {"name": name, "arguments": args})


def protocol_sessions(folder):
    out = []
    # the earlier era: initialize first, then calls without _meta
    for v in ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05", "1999-01-01", 7, None):
        s = Session(f"initialize {v}")
        s.raw({"jsonrpc": "2.0", "id": "a", "method": "initialize", "params": {"protocolVersion": v}})
        s.raw({"jsonrpc": "2.0", "id": "b", "method": "tools/list"})
        s.raw({"jsonrpc": "2.0", "id": "c", "method": "ping"})
        s.raw({"jsonrpc": "2.0", "id": "d", "method": "server/discover"})
        s.raw({"jsonrpc": "2.0", "id": "e", "method": "tools/list", "params": {"_meta": MODERN}})
        out.append(s)
    # the current era, and what is refused
    s = Session("modern")
    m = "io.modelcontextprotocol/"
    for method in ("ping", "server/discover", "tools/list", "resources/list", "initialized"):
        s.rpc(method)
    for meta in ({}, {m + "protocolVersion": "2026-07-28"}, {m + "protocolVersion": "2025-11-25",
                                                            m + "clientCapabilities": {}},
                 {m + "protocolVersion": 2026}, {m + "protocolVersion": None}, {m + "protocolVersion": [1]},
                 "x", [1], 5, 0, True, "", [], None, 1.5):
        for method in ("tools/list", "ping", "nothing"):
            s.raw({"jsonrpc": "2.0", "id": 9, "method": method, "params": {"_meta": meta}})
    for params in ([], [1], "x", 0, 3, None, "", {}, {"a": 1}, True, 2.5):
        s.raw({"jsonrpc": "2.0", "id": 10, "method": "ping", "params": params})
        s.raw({"jsonrpc": "2.0", "id": 10, "method": "tools/list", "params": params})
    for rid in (None, 0, -1, 1.5, -0.0, 1e300, 10 ** 30, "x", "日本", True, [1, {"a": None}], {"b": [2.5]}):
        s.raw({"jsonrpc": "2.0", "id": rid, "method": "ping"})
        s.raw({"jsonrpc": "2.0", "id": rid, "method": "tools/list"})
        s.raw({"jsonrpc": "1.0", "id": rid, "method": "ping"})
    for method in (None, 1, 2.5, [1], {"a": 1}, True, "", "tools/LIST"):
        s.raw({"jsonrpc": "2.0", "id": 11, "method": method, "params": {"_meta": MODERN}})
    for bad in (b"[]\n", b"[1, 2]\n", b"1\n", b'"x"\n', b"null\n", b"{}\n", b'{"jsonrpc": "2.0"}\n',
                b'{"jsonrpc": "2.0", "id": 4}\n', b'{"jsonrpc": 2.0, "id": 4, "method": "ping"}\n',
                b'{"jsonrpc": "2.0", "id": 4, "result": {}}\n', b'{"jsonrpc": "2.0", "id": 4, "error": {}}\n',
                b'{"id": 5, "result": 1}\n', b'{"jsonrpc": "2.0", "method": "ping"}\n',
                b'{"jsonrpc": "2.0", "method": "tools/call", "params": {"name": 1}}\n',
                b"{ not json\n", b'{"a": 1,}\n', b"[1, ]\n", b'{"a": NaN, "jsonrpc": "2.0", "id": NaN, "method": "ping"}\n',
                b'{"jsonrpc": "2.0", "id": Infinity, "method": "ping"}\n',
                b'{"jsonrpc": "2.0", "id": -Infinity, "method": "x"}\n',
                b'{"jsonrpc": "2.0", "id": 1, "id": 2, "method": "ping", "method": "x"}\n',
                b'\xef\xbb\xbf{"jsonrpc": "2.0", "id": 1, "method": "ping"}\n',
                b'{"jsonrpc": "2.0", "id": "\\u00e9\\ud83c\\udf82\\n", "method": "ping"}\n',
                b'{"jsonrpc": "2.0", "id": 1' + b"0" * 5000 + b', "method": "ping"}\n',
                b'{"jsonrpc": "2.0", "id": 1e400, "method": "ping"}\n',
                b"   \n", b"\n", b"\t \x0c\n", "\u3000\u00a0\n".encode(), b"  {\"jsonrpc\": \"2.0\", \"id\": 1, \"method\": \"ping\"}  \n",
                "\u2028{\"jsonrpc\": \"2.0\", \"id\": 1, \"method\": \"ping\"}\u0085\n".encode(),
                b'{"jsonrpc": "2.0", "id": 1, "method": "ping"}\r\n{"jsonrpc": "2.0", "id": 2, "method": "ping"}\r'
                b'{"jsonrpc": "2.0", "id": 3, "method": "ping"}\r\r\n',
                b'{"jsonrpc": "2.0", "id": "a\\rb", "method": "ping"}\n', b'{"jsonrpc"\r: "2.0"}\n'):
        s.raw(bad)
    out.append(s)
    # tools/call: names, arguments, and each tool's schema
    s = Session("calls")
    for name in (None, 1, 1.5, True, "", "nope", "Read_project", [1], {"a": 1}):
        s.rpc("tools/call", {"name": name, "arguments": {}})
    for args in ([], [1], "x", 0, 5, None, True, {"folder": folder, "nope": 1}):
        s.rpc("tools/call", {"name": "read_project", "arguments": args})
    s.rpc("tools/call", {"name": "read_project"})
    s.rpc("tools/call", {})
    wrong = [{}, {"folder": 5}, {"folder": None}, {"folder": [folder]}, {"folder": folder, "extra": True},
             {"folder": folder, "keys": "down"}, {"folder": folder, "keys": [1]}, {"folder": folder, "media": "no"},
             {"folder": folder, "standard": "SECAM"}, {"folder": folder, "files": []}, {"folder": folder, "files": [3]},
             {"folder": folder, "state": "pressed"}, {"folder": folder, "format": "vhs", "output": "tape"},
             {"folder": folder, "project": []}, {"folder": folder, "patch": "x"}, {"folder": folder, "silence": "5"},
             {"folder": folder, "names": "A"}, {"folder": folder, "menu": 1}, {"folder": folder, "job": 1},
             {"folder": folder, "preset": "nope"}, {"folder": folder, "test_disc": "vhs"},
             {"folder": folder, "label": 5, "sample": "yes", "overwrite": 1}]
    for name in ("project_format", "create_project", "read_project", "write_project", "edit_project", "import_media",
                 "validate", "preview_menu", "simulate", "chapters_from_names", "import_psd", "convert_chapter_menu",
                 "project_templates", "import_from_template", "build", "build_status", "doctor"):
        for args in wrong:
            if args or name not in ("project_templates", "doctor", "project_format"):
                s.call(name, **args)
    out.append(s)
    # the folders it may use: outside the root, relative, ~, empty, NUL, links
    s = Session("paths")
    home = os.path.join(folder, "home")
    for f in ("", "   ", "relative/x", "./basic", "~", "~/", "~/x", "~root", "~nosuchuser/x", "/", "/etc",
              folder, folder + "/", folder + "/../", folder + "/basic/..", folder + "/./basic", " " + folder + "/basic ",
              folder + "/basic\0x", "rel\0x", folder + "x", folder + "/nothere", folder + "/link-out",
              folder + "/link-in", folder + "/named/show.json", os.path.dirname(folder), home):
        for name in ("read_project", "build_status", "create_project", "validate", "simulate"):
            s.call(name, folder=f)
    out.append(s)
    return out


def project_sessions(folder, template, projects, rng):
    out = []
    # (the files of the template, at the place each run's copy has them)
    files = sorted(os.path.join(folder, os.path.relpath(dp, template), f) for dp, _, fs in os.walk(template)
                   for f in fs if "/home/" not in dp and not f.endswith(".json"))
    for name, data in sorted(projects.items()):
        if name.endswith(".json"):
            continue
        d = os.path.join(folder, name)
        s = Session(f"project {name}", legacy=rng.choice([None, None, "2025-06-18"]))
        s.call("read_project", folder=d)
        s.call("validate", folder=d, media=False)
        if "random(" not in json.dumps(data):
            for _ in range(2):
                s.call("simulate", folder=d, keys=rng.sample(KEYS, rng.randint(0, 6)))
        s.call("simulate", folder=d, keys=["down,up"])
        titles = [t.get("id") for t in (data or {}).get("titles") or [] if isinstance(t, dict)] \
            if isinstance(data, dict) else []
        for t in titles[:2] + ["nope"]:
            s.call("convert_chapter_menu", folder=d, title=str(t))
        s.call("read_project", folder=d)
        if isinstance(data, dict):
            s.call("write_project", folder=d, project=data)
        for patch in rng.sample([{"disc": {"label": "PATCHED"}}, {"titles": None}, {"menus": []},
                                 {"disc": {"standard": "SECAM"}}, {"disc": None}, {"version": 2},
                                 {"disc": {"label": None, "font": "fonts/good.ttf"}}, {"new": {"a": [1, None]}},
                                 {"titles": [{"id": "t1", "source": "media/x.mp4"}]}], 3):
            s.call("edit_project", folder=d, patch=patch)
        picks = rng.sample(files, min(3, len(files)))
        s.call("import_media", folder=d, files=picks + [picks[0], folder + "/nothere.mp4",
                                                       os.path.join(d, "project.oncemore.json")])
        s.call("import_media", folder=d, files=["/etc/hostname"])
        s.call("read_project", folder=d)
        out.append(s)
    return out


def making_sessions(folder, rng):
    from oncemore import presets
    out = []
    s = Session("create")
    for k, args in enumerate([{}, {"label": "  Show  "}, {"label": "   "}, {"label": "発表会", "standard": "PAL"},
                              {"aspect": "4:3", "standard": "NTSC"}]):
        d = os.path.join(folder, "made", f"e{k}")
        s.call("create_project", folder=d, **args)
        s.call("create_project", folder=d, **args)
        s.call("create_project", folder=d, overwrite=True, label="AGAIN")
        s.call("read_project", folder=d)
    for p in presets.list_presets():
        d = os.path.join(folder, "made", p["id"])
        s.call("create_project", folder=d, preset=p["id"])
        s.call("create_project", folder=d, preset=p["id"], label="Mine", standard="PAL", aspect="4:3",
               overwrite=True)
        s.call("validate", folder=d, media=False)
    s.call("create_project", folder=os.path.join(folder, "basic"))
    s.call("create_project", folder=os.path.join(folder, "notjson"), overwrite=True)
    s.call("create_project", folder=os.path.join(folder, "named", "show.json"))
    s.call("create_project", folder=os.path.join(folder, "made", "x", "y", "z"), label="deep")
    s.call("create_project", folder=folder + "/../outside")
    # (what these tools check before they run a program)
    d = os.path.join(folder, "basic")
    for args in ({"names": []}, {"names": ["A", " "]}, {"names_file": "../../x.csv"}, {"names": ["A"], "preroll": -1},
                 {"names": ["A"], "preroll": 1e400}, {"names": ["A"], "silence": 10 ** 400},
                 {"names": ["A"], "preroll": 10 ** 400}, {"names": ["A"], "marker": "/etc/x.wav"},
                 {"names": ["A"], "edge_end": 10 ** 400, "edge": 1}):
        s.call("chapters_from_names", folder=d, **args)
    s.call("chapters_from_names", folder=os.path.join(folder, "empty"), names=["A"])
    for psd in ("/etc/x.psd", "../../../x.psd", "/"):
        s.call("import_psd", folder=d, psd=psd, menu="m")
    for name in ("preview_menu", "build", "import_from_template", "validate"):
        s.call(name, folder=os.path.join(folder, "empty"), template="x")
        s.call(name, folder="/etc", template="x")
    for job in ("x", ""):
        s.call("build_status", folder=d, job=job)
    out.append(s)
    # the project templates in $HOME's library (the workspace's "basic" and
    # "rich"), listed and brought into projects (step 9c, DECISIONS §430)
    s = Session("templates")
    s.call("project_templates")
    for target, args in (("basic", {"template": "rich"}), ("rich", {"template": "basic", "titles": True}),
                         ("small", {"template": "rich", "menus": False, "disc": True, "titles": True}),
                         ("small", {"template": "basic", "menus": True, "disc": True}),
                         ("bluray", {"template": "rich", "menus": False}), ("basic", {"template": "nope"}),
                         ("basic", {"template": "../x"}), ("basic", {"template": 5}), ("basic", {}),
                         ("notjson", {"template": "rich"}), ("empty", {"template": "rich"}),
                         ("invalid0", {"template": "basic"})):
        s.call("import_from_template", folder=os.path.join(folder, target), **args)
        s.call("read_project", folder=os.path.join(folder, target))
    s.call("project_templates")
    out.append(s)
    return out


def bad_streams():
    """Sessions the server stops on, or reads to the end without a newline."""
    ping = b'{"jsonrpc": "2.0", "id": 1, "method": "ping"}'
    return [("not utf-8", [b"\xff" + ping + b"\n" + ping + b"\n"]),
            ("cut utf-8", [b'{"jsonrpc": "2.0", "id": "\xe3\x81']),
            ("surrogate bytes", [b'\xed\xa0\x80' + ping + b"\n"]),
            ("no newline", [ping]),
            ("cr at the end", [ping + b"\r"]),
            ("deep but read", [b'{"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {"x": '
                               + b"[" * 900 + b"]" * 900 + b"}}\n"]),
            # (the nesting json.loads reads in this Python's server, and one more)
            *[(f"nesting {n + 2}", [b'{"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {"x": '
                                    + b"[" * n + b"]" * n + b"}}\n" + ping + b"\n"])
              for n in (LIMIT - 2, LIMIT - 1)],
            ("too deep", [b'{"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {"x": '
                          + b"[" * 20000 + b"]" * 20000 + b"}}\n" + ping + b"\n"])]


def _listing(root):
    from oncemore.gui.server import backup_order
    from tests.rust_parity_cmdline import _listing as listing
    out, k = {}, 0
    # (oldest first as the app reads them: two of one second are X.json and
    # X-2.json, which the letters put the other way round)
    for path, h in sorted(listing(root, names=True).items(),
                          key=lambda x: (os.path.dirname(x[0]), backup_order(os.path.basename(x[0])))):
        if re.match(r".*\.oncemore-backup/project-\d{8}-\d{6}(-\d+)?\.json$", path):
            k += 1
            path = os.path.join(os.path.dirname(path), f"backup{k}")
        out[path] = h
    return out


class BackupsOfOneSecond(unittest.TestCase):
    def test_the_same_whatever_the_clock_said(self):
        got = []
        for names in (("project-20261222-081900.json", "project-20261222-081900-2.json"),
                      ("project-20261222-081900.json", "project-20261222-081901.json")):
            with tempfile.TemporaryDirectory() as d:
                os.makedirs(os.path.join(d, ".oncemore-backup"))
                for n, text in zip(names, ("first", "second")):
                    with open(os.path.join(d, ".oncemore-backup", n), "w") as f:
                        f.write(text)
                got.append(_listing(d))
        self.assertEqual(got[0], got[1])


@unittest.skipUnless(CARGO, "cargo is not installed")
class RustMcpParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests import rust_parity_cmdline
        cls.bin = build_rust()
        cls.tmp = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-mcp422-"))
        cls.template = os.path.join(cls.tmp, "template")
        cls.rng = random.Random(422)
        cls.space = rust_parity_cmdline.workspace(cls.rng, cls.template)
        os.symlink("/etc", os.path.join(cls.template, "link-out"))
        os.symlink(os.path.join(cls.template, "basic"), os.path.join(cls.template, "link-in"))
        cls.folder = os.path.join(cls.tmp, "run")
        bare = os.path.join(cls.tmp, "bin")            # (no programs: ffmpeg is not asked)
        os.makedirs(bare)
        cls.env = dict(os.environ, PATH=bare, HOME=os.path.join(cls.folder, "home"), PYTHONPATH=ROOT,
                       ONCEMORE_FONT=os.path.join(cls.folder, "fonts", "good.ttf"),
                       ONCEMORE_CONFIG=os.path.join(cls.folder, "config"),
                       ONCEMORE_CACHE=os.path.join(cls.folder, "cache"), TZ="UTC")
        for k in ("ONCEMORE_FFMPEG", "ONCEMORE_FFPROBE", "ONCEMORE_RUST_AS_PYTHON"):
            cls.env.pop(k, None)
        # (no ffmpeg anywhere: on macOS Homebrew's ffmpeg-full keg is found
        # outside PATH unless the variables name a program that is not there; §425)
        for k in ("ONCEMORE_FFMPEG", "ONCEMORE_FFPROBE"):
            cls.env[k] = os.path.join(bare, "absent-" + k.lower())
        cls.version = ".".join(map(str, sys.version_info[:3]))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def serve(self, rust, lines, args=None, env=None):
        """One session: (exit status, stdout, stderr, the files left)."""
        shutil.rmtree(self.folder, ignore_errors=True)
        shutil.copytree(self.template, self.folder, symlinks=True)
        cmd = [self.bin, "cli-as", self.version] if rust else [sys.executable, "-m", "oncemore"]
        cmd += ["mcp"] + (["--root", self.folder] if args is None else args)
        r = subprocess.run(cmd, input=b"".join(lines), capture_output=True, env=env or self.env, cwd=self.folder,
                           timeout=600)
        return r.returncode, r.stdout, r.stderr, _listing(self.folder)

    def same(self, name, lines, args=None, env=None):
        py = self.serve(False, lines, args, env)
        rs = self.serve(True, lines, args, env)
        if py[:2] != rs[:2]:
            a, b = py[1].split(b"\n"), rs[1].split(b"\n")
            k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            self.fail(f"{name}: the servers differ (status {py[0]} / {rs[0]}) at line {k + 1}\n"
                      f"  Python: {a[k][:1500] if k < len(a) else b'<none>'!r}\n"
                      f"  Rust:   {b[k][:1500] if k < len(b) else b'<none>'!r}\n  Rust stderr: {rs[2][-800:]!r}")
        self.assertEqual(py[3], rs[3], f"{name}: the files left differ")
        if not py[2]:
            self.assertEqual(rs[2], b"", name)
        return py

    def replies(self, out):
        return [json.loads(x) for x in out[1].splitlines()]

    def test_protocol(self):
        n = 0
        for s in protocol_sessions(self.folder):
            n += len(self.replies(self.same(s.name, s.lines)))
        self.assertGreater(n, 600)

    def test_projects(self):
        sessions = project_sessions(self.folder, self.template, self.space["projects"], self.rng)
        self.assertGreater(len(sessions), 50)
        ok = written = 0
        for s in sessions:
            for r in self.replies(self.same(s.name, s.lines)):
                res = r.get("result") or {}
                if res.get("isError") is False:
                    ok += 1
                    sc = res["structuredContent"]
                    written += "imported" in sc or "folder" in sc
        self.assertGreater(ok, 250)
        self.assertGreater(written, 150)

    def test_making_and_refusing(self):
        for s in making_sessions(self.folder, self.rng):
            replies = self.replies(self.same(s.name, s.lines))
            if s.name != "templates":
                self.assertGreater(len(replies), 60)
                continue
            # (templates listed, and brought into projects: step 9c)
            done = [r["result"]["structuredContent"] for r in replies if r["result"].get("isError") is False]
            self.assertEqual(sum(1 for x in done if "presets" in x and len(x["templates"]) == 2), 2)
            self.assertGreater(sum(1 for x in done if "renamed" in x), 1)
            self.assertGreater(len(replies) - len(done), 4)

    def test_streams(self):
        for name, lines in bad_streams():
            self.same(name, lines)
        # the default root: the home folder, and several --root
        s = Session("roots")
        for f in ("basic", "home", "home/x", "rich"):
            s.call("create_project", folder=os.path.join(self.folder, f))
        s.call("read_project", folder="~/x")
        self.same("default root", s.lines, args=[])
        self.same("two roots", s.lines, args=["--root", os.path.join(self.folder, "rich"), "--root", "~/"])
        self.same("root /", s.lines, args=["--root", "/"])

    def test_tool_list_and_schemas(self):
        # the tools, their schemas and the instructions, exactly
        s = Session("list")
        s.rpc("tools/list")
        s.rpc("server/discover")
        s.call("project_format")
        py = self.replies(self.same("list", s.lines))
        self.assertEqual(len(py[0]["result"]["tools"]), 17)

    def test_every_tool_is_ported(self):
        # each tool of the list, in a folder with a project and no programs:
        # the same answers, none of them `not_ported` (§437)
        with open(os.path.join(ROOT, "rust", "src", "mcp.rs"), encoding="utf-8") as f:
            self.assertIn("pub const NOT_PORTED_TOOLS: [(&str, &str); 0]", f.read())
        d = os.path.join(self.folder, "basic")
        given = {"create_project": [{"folder": os.path.join(self.folder, "new"), "sample": True},
                                    {"folder": os.path.join(self.folder, "new2"), "test_disc": "dvd"}],
                 "write_project": [{"project": {}}], "edit_project": [{"patch": {}}], "import_media": [{"files": ["/x"]}],
                 "chapters_from_names": [{"names": ["A", "B"]}], "import_psd": [{"psd": "menu.psd", "menu": "m"}],
                 "convert_chapter_menu": [{"title": "t1"}], "import_from_template": [{"template": "rich"}],
                 "build_status": [{"job": "x"}], "build": [{"format": "web"}],
                 "simulate": [{"keys": ["down"]}, {"folder": os.path.join(self.folder, "rich"), "keys": ["down"]}]}
        s = Session("every tool")
        s.rpc("tools/list")
        from oncemore.mcp import Server
        tools = [t["name"] for t in Server().tool_list()]
        for name in tools:
            for args in given.get(name, [{}]):
                s.call(name, **(args if name in ("project_format", "project_templates", "doctor") else {"folder": d, **args}))
        py, rs = (self.serve(rust, s.lines) for rust in (False, True))
        hide = lambda out: re.sub(rb'(\\"|")job(\\"|"): (\\"|")[0-9a-f]{8}', b"JOB", out)       # noqa: E731
        self.assertEqual(hide(py[1]).split(b"\n"), hide(rs[1]).split(b"\n"))
        self.assertNotIn(b"not_ported", rs[1])

    def test_media_tools(self):
        # the tools that run programs: doctor, the sample and the test disc,
        # validate with its media, a menu's picture, chapters from pauses, a
        # menu from a design, simulate for clips, and builds to their end
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            self.skipTest("ffmpeg is not installed")
        from tests import test_psdmenu
        d, made = os.path.join(self.folder, "show"), os.path.join(self.tmp, "made")
        env = dict(self.env, PATH=os.environ["PATH"])
        for k in ("ONCEMORE_FFMPEG", "ONCEMORE_FFPROBE", "ONCEMORE_FONT"):
            env.pop(k)
        os.makedirs(made, exist_ok=True)
        with open(os.path.join(made, "menu.psd"), "wb") as f:
            f.write(test_psdmenu.design())
        subprocess.run([ffmpeg, "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=440:d=30:r=48000,volume=0:enable='between(t,8,11)+between(t,18,22)'",
                        "-f", "lavfi", "-i", "testsrc=s=320x240:r=30000/1001:d=30", "-map", "1:v", "-map", "0:a",
                        "-c:v", "mpeg2video", "-c:a", "ac3", "-shortest", os.path.join(made, "talks.mpg")], check=True)
        with open(os.path.join(made, "names.csv"), "w", encoding="utf-8") as f:
            f.write("Name\nOne\nTwo\nThree\n")
        clips = {"id": "cut", "clips": [{"source": "media/talks.mpg", "out": 4}, {"source": "media/talks.mpg", "in": 5, "out": 9}]}
        talk = {"id": "talk", "source": "media/talks.mpg"}
        names = {"names": ["Opening", 'Say "hi", all', "Panel"], "silence": 2}

        def session(ask, wait):
            ask("doctor")
            ask("create_project", folder=d, sample=True, standard="NTSC")
            ask("create_project", folder=d, sample=True)
            ask("create_project", folder=os.path.join(self.folder, "test"), test_disc="bluray", standard="PAL")
            ask("validate", folder=d)
            ask("validate", folder=os.path.join(self.folder, "test"))
            ask("preview_menu", folder=d)
            ask("preview_menu", folder=d, state="select", button="nope")
            ask("preview_menu", folder=d, state="select")
            ask("preview_menu", folder=d, menu="nope")
            for x in ("menu.psd", "talks.mpg", "names.csv"):
                shutil.copy(os.path.join(made, x), os.path.join(d, "media", x))
            ask("import_psd", folder=d, psd="media/menu.psd", menu="art", first_play=False)
            ask("import_psd", folder=d, psd="media/none.psd", menu="art")
            ask("edit_project", folder=d, patch={"titles": [talk, clips], "menus": [], "disc": {"first_play": None}})
            ask("simulate", folder=d, keys=["enter", "next", "seek:3", "end"])
            ask("validate", folder=d)
            ask("chapters_from_names", folder=d, **names)
            ask("chapters_from_names", folder=d, names_file="media/names.csv", silence=2, menu={"heading": "SHOW", "columns": 1})
            ask("chapters_from_names", folder=d, names=["One"], silence=2)
            ask("chapters_from_names", folder=d, title="cut", **names)
            ask("chapters_from_names", folder=d, title="nope", **names)
            ask("chapters_from_names", folder=d, menu={"nope": 1}, **names)
            ask("chapters_from_names", folder=d, no_menu=True, edge_start=9, **names)
            ask("chapters_from_names", folder=d, marker="media/none.wav", **names)
            ask("chapters_from_names", folder=d, write=True, **names)
            ask("read_project", folder=d)
            wait(ask("build", folder=d, output="folder", fast=True))
            wait(ask("build", folder=d, format="web", fast=True))
            wait(ask("build", folder=d, fast=True))
            ask("edit_project", folder=d, patch={"titles": [{"id": "t", "source": "media/names.csv"}], "menus": [],
                                                 "disc": {"first_play": None}})
            ask("validate", folder=d)
            wait(ask("build", folder=d))
            ask("build_status", folder=d, job="nope")

        got = []
        for rust in (False, True):
            shutil.rmtree(self.folder, ignore_errors=True)
            shutil.copytree(self.template, self.folder, symlinks=True)
            cmd = [self.bin, "cli-as", self.version] if rust else [sys.executable, "-m", "oncemore"]
            p = subprocess.Popen(cmd + ["mcp", "--root", self.folder], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 env=env, cwd=self.folder)
            said = []

            def send(name, args):
                p.stdin.write((json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                    "_meta": MODERN, "name": name, "arguments": args}}) + "\n").encode())
                p.stdin.flush()
                return p.stdout.readline().decode()

            def words(line):
                line = re.sub(r'(sha256\\?": \\?")[0-9a-f]{64}', r"\1SHA", line)
                line = re.sub(r"oncemore-mcp-\w+", "oncemore-mcp-TMP", line)
                line = re.sub(r" @ 0x[0-9a-f]+\]", " @ AT]", line)
                return re.sub(r'(\\?"job\\?": \\?")[0-9a-f]{8}', r"\1JOB", line)

            def ask(name, **args):
                line = send(name, args)
                said.append((name, words(line)))
                return json.loads(line)["result"].get("structuredContent") or {}

            def wait(job):
                end = time.monotonic() + 600
                while True:
                    line = send("build_status", {"folder": job["folder"], "job": job["job"]})
                    st = json.loads(line)["result"]["structuredContent"]
                    if st["done"]:
                        break
                    self.assertEqual(list(st)[:4], ["done", "ok", "steps", "current"])
                    self.assertLess(time.monotonic(), end)
                    time.sleep(0.05)
                said.append(("build_status", words(line)))

            try:
                session(ask, wait)
                p.stdin.close()
                self.assertEqual(p.wait(timeout=60), 0)
            finally:
                p.kill()
                p.wait()
                p.stdout.close()
            files = {k: v for k, v in _listing(d).items() if not k.endswith((".iso", ".log"))}
            got.append((said, files))
        (a, fa), (b, fb) = got
        for (name, x), (_, y) in zip(a, b):
            if x != y:
                k = next((i for i, (m, n) in enumerate(zip(x, y)) if m != n), min(len(x), len(y)))
                self.fail(f"{name}: the servers differ at {k}\n  Python: {x[max(0, k - 300):k + 600]}\n"
                          f"  Rust:   {y[max(0, k - 300):k + 600]}")
        self.assertEqual(sorted(fa), sorted(fb))
        self.assertEqual([k for k in fa if fa[k] != fb[k]], [])
        done = [json.loads(y)["result"] for name, y in b if name == "build_status"]
        self.assertEqual([r["structuredContent"]["ok"] for r in done[:4]], [True, True, True, False])
        self.assertEqual(sum(1 for name, y in b if name == "preview_menu" and '"image/png"' in y), 2)
        self.assertNotIn("not_ported", str(b))

    def test_simulate_laid_out(self):
        # with an ffmpeg that draws text, simulate lays the menus out as
        # they will be drawn (menu.MenuBuilder in Rust since step 9c; §430)
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            self.skipTest("ffmpeg is not installed")
        progs = os.path.join(self.tmp, "real")
        os.makedirs(progs, exist_ok=True)
        for name in ("ffmpeg", "ffprobe"):
            found = shutil.which(name)
            if found and not os.path.exists(os.path.join(progs, name)):
                os.symlink(found, os.path.join(progs, name))
        env = dict(self.env, PATH=progs, ONCEMORE_FFMPEG=os.path.join(progs, "ffmpeg"),
                   ONCEMORE_FFPROBE=os.path.join(progs, "ffprobe"))
        s = Session("laid out")
        rng = random.Random(430)
        names = [n for n, data in sorted(self.space["projects"].items())
                 if isinstance(data, dict) and not any(isinstance(t, dict) and t.get("clips")
                                                       for t in data.get("titles") or [])]
        for name in names[:12] + ["basic"]:
            s.call("simulate", folder=os.path.join(self.folder, name), keys=rng.sample(KEYS, rng.randint(1, 6)))
        replies = self.replies(self.same("laid out", s.lines, env=env))
        ok = [r for r in replies if "result" in r and not r["result"].get("isError")]
        self.assertGreater(len(ok), 4)
        for r in replies:
            self.assertNotIn("not_ported", json.dumps(r))

    def test_no_free_space(self):
        # import_media on a disk said to be full: refused before the copy (§439)
        s = Session("full disk")
        big = os.path.join(self.template, "big.mp4")
        with open(big, "wb") as f:
            f.truncate(5 * 10 ** 9)
        self.addCleanup(os.remove, big)
        d = os.path.join(self.folder, "basic")
        with open(os.path.join(self.template, "small.mp4"), "wb") as f:
            f.write(b"x" * 900)
        self.addCleanup(os.remove, os.path.join(self.template, "small.mp4"))
        for name in ("small.mp4", "big.mp4"):
            s.call("import_media", folder=d, files=[os.path.join(self.folder, name)])
        env = dict(self.env, **full_disk(os.path.join(self.tmp, "full"), 1000))
        out = [self.serve(rust, s.lines, env=env) for rust in (False, True)]
        self.assertEqual(out[0][:2], out[1][:2])
        self.assertEqual(sorted(out[0][3]), sorted(out[1][3]))
        small, large = (r["result"] for r in self.replies(out[1]))
        self.assertFalse(small["isError"])
        self.assertTrue(large["isError"])
        self.assertIn("not enough free space: the imported file need about 5.0 GB", large["content"][0]["text"])
        self.assertIn("basic/media/small.mp4", out[1][3])
        self.assertNotIn("basic/media/big.mp4", out[1][3])

    def test_interactive(self):
        # an assistant waits for each answer before it sends the next line
        times = []
        for rust in (False, True):
            cmd = [self.bin, "cli-as", self.version] if rust else [sys.executable, "-m", "oncemore"]
            shutil.rmtree(self.folder, ignore_errors=True)
            shutil.copytree(self.template, self.folder, symlinks=True)
            start = time.monotonic()
            p = subprocess.Popen(cmd + ["mcp", "--root", self.folder], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 env=self.env, cwd=self.folder)
            got = []
            for k, line in enumerate([{"method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                                      {"method": "tools/list"},
                                      {"method": "tools/call", "params": {"name": "read_project", "arguments": {
                                          "folder": os.path.join(self.folder, "basic")}}}]):
                p.stdin.write((json.dumps(dict(line, jsonrpc="2.0", id=k)) + "\r").encode())
                p.stdin.flush()
                if k:
                    got.append(p.stdout.readline())
            p.stdin.write(b"\n")
            p.stdin.close()
            got.append(p.stdout.readline())
            self.assertEqual(p.wait(timeout=60), 0)
            p.stdout.close()
            times.append(time.monotonic() - start)
            if rust:
                self.assertEqual(got, py_got)
            py_got = got
        self.assertEqual(len(py_got), 3)


if __name__ == "__main__":
    unittest.main()
