"""What 2.0 added is made by the Rust engine alone (DECISIONS §491).

A key only 2.0 knows is marked "since": "2.0" in the schema. The Python engine
refuses a project that uses one, with a sentence; the page draws a control for
it only when the engine behind it is the Rust one; a command of 2.0 is in both
engines' help and refused by Python; and ONCEMORE_AS_1_6, which the parity
tests set, leaves out what the two could not have in common.
"""

import copy
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import unittest

from oncemore import cli, project, schemalite
from oncemore.errors import ProjectError
from tests import test_gui

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARGO = shutil.which("cargo")
API = os.path.join(ROOT, "rust", "src", "gui", "api.rs")


def schema():
    with open(os.path.join(ROOT, "oncemore", "project.schema.json"), encoding="utf-8") as f:
        return json.load(f)


def marks(node, path=()):
    """(path in the schema, version) of each "since"."""
    if isinstance(node, dict):
        # (a property may be named "since": its value is a schema)
        if isinstance(node.get("since"), str) and path[-1:] != ("properties",):
            yield path, node["since"]
        for k, v in node.items():
            yield from marks(v, path + (k,))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from marks(v, path + (i,))


SMALL = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "old": {"type": "integer"},
        "new": {"type": "object", "since": "2.0",
                "properties": {"inside": {"type": "integer", "since": "2.0"}}},
        "list": {"type": "array", "items": {"$ref": "#/$defs/item"}},
        "kind": {"default": "a", "anyOf": [{"enum": ["a", "b"]}, {"enum": ["c"], "since": "2.0"}]},
        "named": {"type": "object", "additionalProperties": {"$ref": "#/$defs/item"}}},
    "$defs": {"item": {"type": "object", "properties": {"x": {"type": "integer"},
                                                        "y": {"type": "integer", "since": "2.0"}}}}}


class TestTheMark(unittest.TestCase):
    def newer(self, data):
        self.assertEqual(schemalite.validate(data, SMALL), [])      # (the mark changes no rule)
        return [p for p, v in schemalite.newer(data, SMALL)]

    def test_keys(self):
        self.assertEqual(self.newer({"old": 1, "kind": "b", "list": [{"x": 1}], "named": {"n": {"x": 2}}}), [])
        self.assertEqual(self.newer({"new": {"inside": 3}}), ["new"])
        self.assertEqual(self.newer({"list": [{"x": 1}, {"y": 1}, {"x": 1, "y": 2}]}), ["list[1].y", "list[2].y"])
        self.assertEqual(self.newer({"named": {"n": {"y": 1}}}), ["named.n.y"])

    def test_a_new_value_of_an_old_key(self):
        self.assertEqual(self.newer({"kind": "c"}), ["kind"])

    def test_the_real_schema(self):
        """Each mark is a version, on a property or on a value of one: where `newer` looks."""
        for path, version in marks(schema()):
            self.assertEqual(version, "2.0", path)
            self.assertTrue(path[-2] in ("properties", "anyOf", "oneOf"), path)


class TestPythonRefuses(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        with open(os.path.join(ROOT, "examples", "basic", "project.oncemore.json"), encoding="utf-8") as f:
            self.data = json.load(f)

    def test_a_key_of_2_0(self):
        marked = copy.deepcopy(project.load_schema())
        marked["properties"]["disc"] = {"$ref": "#/$defs/disc"}
        marked["$defs"]["disc"]["properties"]["later_on"] = {"type": "integer", "since": "2.0"}
        self.data["disc"]["later_on"] = 1
        kept = project.load_schema
        project.load_schema = lambda: marked
        self.addCleanup(setattr, project, "load_schema", kept)
        with self.assertRaises(ProjectError) as e:
            project.build_project(self.data, os.path.join(self.tmp, "p.json"), check_files=False)
        self.assertEqual(e.exception.code, "needs_2_0")
        self.assertEqual(e.exception.issues, [{"path": "disc.later_on",
                                               "message": "this needs oncemore 2.0; this is the 1.6 engine"}])

    def test_every_marked_key_is_refused(self):
        """Every key of the schema with a mark: Python's `newer` sees it, wherever it stands."""
        whole = schema()

        def example(node):
            """A value the schema part takes."""
            while "$ref" in node:
                node = whole["$defs"][node["$ref"].rsplit("/", 1)[1]]
            for kw in ("anyOf", "oneOf"):
                if kw in node:
                    return example(next((n for n in node[kw] if "since" in n), node[kw][0]))
            if "enum" in node:
                return node["enum"][0]
            return {"object": {}, "array": [], "string": "x", "integer": node.get("minimum", 1), "number": 1,
                    "boolean": True, "null": None}[node["type"] if isinstance(node["type"], str) else node["type"][0]]
        for path, _ in marks(whole):
            part = whole
            for k in path[:path.index("properties", -2 if path[-2] == "properties" else 0)
                          if path[-2] == "properties" else -4]:   # (a value: [..., "properties", key, "anyOf", n])
                part = part[k]
            # the object the key belongs to, with the key alone (what is required may be missing)
            key = path[-1] if path[-2] == "properties" else path[-3]
            with self.subTest(".".join(map(str, path))):
                found = schemalite.newer({key: example(part["properties"][key])}, dict(part, required=[]), whole)
                self.assertTrue(found, path)

    def test_a_command_of_2_0(self):
        with self.assertRaises(ProjectError) as e:
            cli.in_2_0("try")(None, None)
        self.assertEqual((e.exception.code, e.exception.message),
                         ("needs_2_0", "try: this needs oncemore 2.0; this is the 1.6 engine"))


class TestThePage(unittest.TestCase):
    def test_words(self):
        with open(os.path.join(ROOT, "oncemore", "gui", "static", "app.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertEqual(len(re.findall(r"\berr_needs_2_0: ", js)), 2)       # (English, Japanese)
        self.assertIn('const is2 = () => S.engine === "rust";', js)
        self.assertIn('S.engine = r.engine || "python";', js)


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestTheMenus(unittest.TestCase):
    """A command marked in2 is in no menu, key or list without the Rust engine, and in all of them with it."""

    def test_a_command_of_2_0(self):
        with tempfile.TemporaryDirectory() as d, sync_playwright() as p:
            server = test_gui.GuiServer(d)
            self.addCleanup(server.close)
            server.call("/api/new", "POST", {"sample": True})
            browser = test_gui.TestGuiBrowser.launch(self, p)
            page = browser.new_page(locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{server.base}/#token={server.app.token}")
            page.wait_for_function("() => typeof S !== 'undefined' && !!S.project")
            page.evaluate("""() => {
              window.ran = 0; I18N.en.cmd_x2 = "Only in 2.0"; I18N.en.m_x2 = "All of 2.0";
              COMMANDS.x2 = { in2: true, key: "mod+9", run: () => { window.ran += 1; } };
              MENUBAR[0][1].unshift("x2", ["m_x2", ["x2"]]); }""")
            looks = """(engine) => { S.engine = engine; window.ran = 0; runCommand("x2");
              const items = menuItems(MENUBAR[0][1]).map((x) => x.label); shortcutsSheet();
              const listed = !!document.querySelector("#modal [data-cmd=x2]"); closeModal();
              return [items.filter((x) => /2\\.0/.test(x)), listed, window.ran]; }"""
            for engine, want in (("python", [[], False, 0]), ("rust", [["Only in 2.0", "All of 2.0"], True, 1])):
                self.assertEqual(page.evaluate(looks, engine), want, engine)
                page.keyboard.press("ControlOrMeta+9")
                self.assertEqual(page.evaluate("window.ran"), 2 * want[2], engine)
            self.assertEqual(errors, [])
            browser.close()


@unittest.skipUnless(CARGO, "cargo is not installed")
class TestTheRustEngine(unittest.TestCase):
    """The state names the engine, unless it is asked as 1.6; each endpoint is in a list, and each new one asks
    for the token."""

    @classmethod
    def setUpClass(cls):
        from tests.rust_gui_parity import build_rust
        cls.bin = build_rust()
        cls.tmp = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        cls.show = os.path.join(cls.tmp, "show")
        shutil.copytree(os.path.join(ROOT, "examples", "basic"), cls.show)

    def serve(self, **more):
        from tests.rust_gui_parity import Server
        env = dict(os.environ, HOME=self.tmp, ONCEMORE_CONFIG=os.path.join(self.tmp, "config"),
                   ONCEMORE_CACHE=os.path.join(self.tmp, "cache"), ONCEMORE_UPDATE_AT_START="0")
        env.pop("ONCEMORE_AS_1_6", None)
        env.update(more)
        server = Server([self.bin, "gui", self.show, "--no-browser"], env)
        self.addCleanup(server.close)
        return server

    @staticmethod
    def ask(server, method, name, token=True):
        head = f"X-Oncemore-Token: {server.token}\r\n" if token else ""
        s = socket.create_connection(("127.0.0.1", server.port), timeout=60)
        with s:
            s.sendall((f"{method} /api/{name} HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n{head}"
                       "Content-Length: 2\r\n\r\n{}").encode())
            got = b""
            while chunk := s.recv(1 << 16):
                got += chunk
        return got

    def state(self, **more):
        return json.loads(self.ask(self.serve(**more), "GET", "state").partition(b"\r\n\r\n")[2])

    def test_the_state_names_it(self):
        self.assertEqual(self.state()["engine"], "rust")
        self.assertNotIn("engine", self.state(ONCEMORE_AS_1_6="1"))

    def test_every_endpoint_is_listed(self):
        with open(API, encoding="utf-8") as f:
            src = f.read()
        lists = {name: re.findall(r'"(\w+)"', src.split(f"pub const {name}", 1)[1].split("];", 1)[0])
                 for name in ("PORTED", "NEW_IN_2")}
        arms = set()
        for name in sorted(os.listdir(os.path.dirname(API))):       # (each module's own dispatch)
            if name.endswith(".rs"):
                with open(os.path.join(os.path.dirname(API), name), encoding="utf-8") as f:
                    for part in f.read().split("pub fn dispatch(")[1:]:
                        arms |= set(re.findall(r'^\s+"((?:get|post|put)_\w+)"', part.split("\n}\n", 1)[0], re.M))
        self.assertEqual(arms, set(lists["PORTED"]) | set(lists["NEW_IN_2"]))
        self.assertEqual(set(lists["PORTED"]) & set(lists["NEW_IN_2"]), set())
        server = self.serve()
        for name in lists["NEW_IN_2"]:
            method, _, rest = name.partition("_")
            with self.subTest(name):
                self.assertRegex(self.ask(server, method.upper(), rest, token=False)[:13], rb"^HTTP/1\.0 401 ")
                self.assertRegex(self.ask(server, method.upper(), rest)[:13], rb"^HTTP/1\.0 (200|4\d\d) ")

    def test_every_parity_file_asks_as_1_6(self):
        """A parity file whose tests are run by themselves (tools/test_part.py) says so by itself."""
        for name in sorted(os.listdir(os.path.join(ROOT, "tests"))):
            if re.fullmatch(r"(test_)?rust_\w*parity\w*\.py", name):
                with open(os.path.join(ROOT, "tests", name), encoding="utf-8") as f:
                    src = f.read()
                if re.search(r"^class \w+\(.*TestCase\):", src, re.M):
                    with self.subTest(name):
                        self.assertRegex(src, r"(?m)^(def|from .* import .*\b) ?setUpModule\b")

    def test_the_tools(self):
        """The MCP server's tools: 2.0's are there, and not when it is asked as 1.6."""
        with open(os.path.join(ROOT, "rust", "src", "mcp_tools_2.json"), encoding="utf-8") as f:
            new = [t["name"] for t in json.load(f)]
        ask = b'{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}\n'
        env = {k: v for k, v in os.environ.items() if k != "ONCEMORE_AS_1_6"}
        listed = []
        for more in ({}, {"ONCEMORE_AS_1_6": "1"}):
            hello = (b'{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18",'
                     b'"capabilities":{},"clientInfo":{"name":"t","version":"1"}}}\n'
                     b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
            r = subprocess.run([self.bin, "cli", "mcp", "--root", self.show], input=hello + ask, capture_output=True,
                               env=dict(env, **more), timeout=60)
            answers = [json.loads(x) for x in r.stdout.splitlines()]
            listed.append([t["name"] for a in answers if a.get("id") == 1 for t in a["result"]["tools"]])
        self.assertGreater(len(listed[1]), 5)
        self.assertEqual(listed[0], listed[1] + new)


if __name__ == "__main__":
    unittest.main()
