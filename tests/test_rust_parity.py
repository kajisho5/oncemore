"""The Rust port of oncemore's core (rust/) against the Python package,
byte for byte (DECISIONS §396, §398).

The test builds the Rust driver with cargo, then runs it and the Python
driver (tests/rust_parity_cli.py, which calls oncemore's own functions) on
the same cases (tests/rust_parity_cases.py: ordinary inputs, edge cases and
refused ones, made the same every time) and compares every line they
print: the result as JSON, or the exception's class and its message.

Ported, and so compared: oncemore.errors (issue, coded, the exit codes),
uops, navigation, schemalite (the project schema, the build request's, and
small schemas for every keyword), navscript (reading, refusing, the
variables and actions, dvdauthor's text, and a run in the simulator),
typeset.wrap and the pure functions of project (times and frames, key
frames, bit rates, actions, page ids, the limits of each format, clips'
starts, buttons' times, names on one line, a chapter menu's layout);
build_project (the whole model, what the build reads off it, and every
problem it finds, on the example projects, the projects the tests build
and thousands of mutations of them, with the same files, font and home
given to both); and lpcmfix, on program streams made with ffmpeg and
broken ones, comparing the files each leaves (§398).

Step 3 (§400): author's command text and dvdauthor XML, the simulator
(keys pressed on built projects, scripts' random numbers from Python's
own generator), graph, json.loads's refusals (message and place, in each
Python's words), request (files read, schema, token, confirmation),
pulldown (elementary and program streams, the files left compared by
hash), templates, encodepresets, presets (new projects written),
chapterfile (text and OGM forms; XML written), layerbreak (IFO bytes,
broken ones included) and space (made-up disks).

Step 4 (§402): zlib (deflate byte for byte, inflate's errors), xml
(expat's tree and messages), namelist (CSV and workbook files, the
template), the encode-preset library's files, the project file read,
DVD images and VIDEO_TS folders, png4, fontcheck, and chapter XML and
Shift_JIS chapter files.

Step 5 (§406): splitdisc (the cut, the two halves, the paths a project
reads, and split() on project folders written for the case, with
build.inspect made up from it), fontfaces (font files read: names, OS/2,
hhea, hmtx, cmap, kern and GPOS; a family's faces, with the font list's
output given by the case) and psd (layered documents, damaged ones
included, and the PNG of their pixels).

Step 6 (§409): report (the reporter's lines and its time left), scenes (the settings, and detect with ffmpeg's output given by the
case), avchd (the layout and its checks), iso (the command, the entries and
make, with the tool's run recorded), clips (resolve, apply, the cache keys,
the rate and the join check, with ffprobe's answers given), slideshow (its
times, transitions, ffmpeg graph, cache name, render and fit to the music),
videots (colours, clock and what the menus and titles become),
titlebuttons, linkfx, bdmenu, convertmenu, printables (the jacket and the
label, their drawtext filters and PDF files) and psdmenu (a layered
document made a menu); ffmpeg and the font list are recorded, not run.

Without cargo the test is skipped, and the lpcmfix test without ffmpeg;
CI installs both on Ubuntu and macOS and fails if anything is skipped there.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import rust_parity_cases

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARGO = shutil.which("cargo")
BIN = None


def setUpModule():
    global BIN
    if not CARGO:
        return
    out = subprocess.run([CARGO, "build", "--release", "--manifest-path", os.path.join(ROOT, "rust", "Cargo.toml"),
                          "--message-format=json-render-diagnostics"], capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError("cargo build failed:\n" + out.stderr)
    for line in out.stdout.splitlines():
        msg = json.loads(line)
        if (msg.get("reason") == "compiler-artifact" and msg.get("executable")
                and msg["target"]["name"] == "oncemore-core"):
            BIN = msg["executable"]
    if not BIN:
        raise RuntimeError("cargo built no oncemore-core executable")


def run_both(cases):
    """(Python's lines, Rust's lines) for the cases."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "cases.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cases, f)
        py = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "rust_parity_cli.py"), path],
                            capture_output=True, cwd=ROOT)
        rs = subprocess.run([BIN, "parity", path], capture_output=True, cwd=ROOT)
    return py, rs


@unittest.skipUnless(CARGO, "cargo is not installed")
class RustParity(unittest.TestCase):
    def check(self, module, cases=None):
        cases = cases if cases is not None else rust_parity_cases.cases(module)
        self.assertGreater(len(cases), 50 if module != "errors" else 20)
        py, rs = run_both(cases)
        self.assertEqual(py.returncode, 0, py.stderr.decode())
        self.assertEqual(rs.returncode, 0, rs.stderr.decode())
        a, b = py.stdout.splitlines(), rs.stdout.splitlines()
        self.assertEqual(len(a), len(cases))
        self.assertEqual(len(b), len(cases))
        for case, x, y in zip(cases, a, b):
            if x != y:
                self.fail(f"{module}: the implementations differ on\n  {json.dumps(case)[:500]}\n"
                          f"  Python: {x[:500].decode()}\n  Rust:   {y[:500].decode()}")
        # (the bytes, not only the lines: the same newlines, nothing after)
        self.assertEqual(py.stdout, rs.stdout)
        return py

    def test_errors(self):
        self.check("errors")

    def test_uops(self):
        self.check("uops")

    def test_navigation(self):
        self.check("navigation")

    def test_schemalite(self):
        self.check("schemalite")

    def test_navscript(self):
        self.check("navscript")

    def test_project(self):
        self.check("project")

    def test_typeset(self):
        self.check("typeset")

    def test_build(self):
        self.check("build")

    def test_build_covers(self):
        # the build's cases hold built projects, projects with problems
        # (whose every issue is compared), projects the schema refuses, and
        # the example projects
        cases = rust_parity_cases.cases("build")
        py, _ = run_both([c for c in cases if c["fn"] == "project.build"])
        kinds = [("project" if "project" in x["ok"] else x["ok"]["code"]) if "ok" in x else x["raise"]
                 for x in map(json.loads, py.stdout.splitlines())]
        self.assertGreater(kinds.count("project"), 300)
        self.assertGreater(kinds.count("project_invalid"), 300)
        self.assertGreater(kinds.count("schema_invalid"), 50)
        self.assertGreater(sum(1 for c in cases if c["args"] and c["args"][0] == {"$file": os.path.join(
            "examples", "basic", "project.oncemore.json")}), 3)

    def test_author(self):
        self.check("author")

    def test_simulate(self):
        self.check("simulate")

    def test_graph(self):
        self.check("graph")

    def test_json(self):
        self.check("json")

    def test_request(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.request_cases(random.Random("request-393"), tmp)
            self.check("request", cases)
            py, _ = run_both(cases)
        lines = [json.loads(x)["ok"] for x in py.stdout.splitlines() if "ok" in json.loads(x)]
        read = [x for x in lines if "path" in x]
        self.assertGreater(len(read), 100)
        self.assertGreater(sum(1 for x in lines if "invalid JSON" in x["read"].get("error", "")), 20)
        self.assertGreater(sum(1 for x in read for c in x["confirmed"] if "titles" in c), 50)

    def test_pulldown(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.pulldown_cases(random.Random("pulldown-393"), tmp, shutil.which("ffmpeg"))
            self.check("pulldown", cases)
            py, _ = run_both(cases)
        lines = [json.loads(x)["ok"] for x in py.stdout.splitlines()]
        files = [x for x in lines if isinstance(x, dict)]
        self.assertGreater(sum(1 for x in files if x.get("ok")), 300)
        self.assertGreater(sum(1 for x in files if "raise" in x), 10)

    def test_templates(self):
        self.check("templates")

    def test_encodepresets(self):
        self.check("encodepresets")

    def test_presets(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            self.check("presets", rust_parity_cases.presets_cases(random.Random("presets-393"), tmp))

    def test_chapterfile(self):
        self.check("chapterfile")

    def test_layerbreak(self):
        self.check("layerbreak")

    def test_space(self):
        self.check("space")

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_lpcmfix(self):
        # the same program streams through both: the counts or errors, and
        # every byte of the files they leave
        import filecmp
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.lpcmfix_cases(random.Random("lpcmfix-393"), tmp, shutil.which("ffmpeg"))
            self.check("lpcmfix", cases)
            files = 0
            for c in cases:
                py, rs = (c["args"][1].replace("{impl}", k) for k in ("py", "rs"))
                if os.path.isfile(py) or os.path.isfile(rs):
                    files += 1
                    self.assertTrue(filecmp.cmp(py, rs, shallow=False), json.dumps(c))
            self.assertGreater(files, 200)

    # -- step 4 (DECISIONS §402) --

    def test_zlib(self):
        self.check("zlib")

    def test_xml(self):
        cases = rust_parity_cases.cases("xml")
        self.check("xml", cases)
        py, _ = run_both(cases)
        lines = [json.loads(x)["ok"] for x in py.stdout.splitlines()]
        self.assertGreater(sum(1 for x in lines if isinstance(x, dict)), 500)
        self.assertGreater(sum(1 for x in lines if isinstance(x, list)), 200)

    def test_namelist(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.namelist_cases(random.Random("namelist-393"), tmp)
            self.check("namelist", cases)
            py, _ = run_both(cases)
            with open(os.path.join(tmp, "py", "テンプレート.xlsx"), "rb") as a, \
                    open(os.path.join(tmp, "rs", "テンプレート.xlsx"), "rb") as b:
                self.assertEqual(a.read(), b.read())
        lines = [json.loads(x) for x in py.stdout.splitlines()]
        found = [x["ok"] for x in lines if isinstance(x.get("ok"), dict) and "ok" in x["ok"]]
        refused = [x["ok"] for x in lines if isinstance(x.get("ok"), dict) and "class" in x["ok"]]
        self.assertGreater(len(found), 200)
        self.assertGreater(len(refused), 150)
        self.assertGreater(sum(1 for x in refused if x["hint"]), 50)

    def test_presetlib(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.presetlib_cases(random.Random("presetlib-393"), tmp)
            self.check("presetlib", cases)
            py, _ = run_both(cases)
        ops = [o for x in py.stdout.splitlines() if isinstance(json.loads(x)["ok"], dict)
               for o in json.loads(x)["ok"]["ops"]]
        self.assertGreater(sum(1 for o in ops if isinstance(o.get("ok"), str)), 100)
        self.assertGreater(sum(1 for o in ops if isinstance(o.get("ok"), dict)), 10)
        self.assertGreater(sum(1 for o in ops if "raise" in o), 200)

    def test_projectfile(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.projectfile_cases(random.Random("projectfile-393"), tmp)
            self.check("projectfile", cases)
            py, _ = run_both(cases)
        lines = [json.loads(x) for x in py.stdout.splitlines()]
        built = [x["ok"] for x in lines if isinstance(x.get("ok"), dict)]
        self.assertGreater(sum(1 for x in built if "project" in x), 50)
        self.assertGreater(sum(1 for x in built if x.get("code") == "bad_json"), 20)
        self.assertGreater(sum(1 for x in built if x.get("code") == "project_not_found"), 20)

    def test_iso(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.iso_cases(random.Random("iso-393"), tmp)
            self.check("iso", cases)
            py, _ = run_both(cases)
        lines = [json.loads(x) for x in py.stdout.splitlines()]
        isos = [x["ok"] for x in lines if isinstance(x.get("ok"), dict)]
        self.assertGreater(sum(1 for x in isos if "ok" in x["chapters"]), 100)
        self.assertGreater(sum(1 for x in isos if "raise" in x["chapters"]), 30)
        self.assertGreater(sum(1 for x in lines if isinstance(x.get("ok"), list) and x["ok"]
                               and isinstance(x["ok"][0], int)), 80)

    def test_png4(self):
        cases = rust_parity_cases.cases("png4")
        self.check("png4", cases)
        py, _ = run_both(cases)
        lines = [json.loads(x) for x in py.stdout.splitlines()]
        drawn = [x["ok"] for x in lines if isinstance(x.get("ok"), dict) and "png" in x["ok"]]
        self.assertGreater(sum(1 for x in drawn if "ok" in x["png"]), 200)
        self.assertGreater(sum(1 for x in lines if isinstance(x.get("ok"), dict) and "size" in x["ok"]), 150)
        self.assertGreater(sum(1 for x in lines if "raise" in x), 150)

    def test_fontcheck(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.fontcheck_cases(random.Random("fontcheck-393"), tmp)
            self.check("fontcheck", cases)
            py, _ = run_both(cases)
        lines = [json.loads(x) for x in py.stdout.splitlines()]
        self.assertGreater(sum(1 for x in lines if isinstance(x.get("ok"), dict) and x["ok"]["count"]), 80)
        self.assertGreater(sum(1 for x in lines if x.get("raise") == "FontError"), 100)
        self.assertGreater(sum(1 for x in lines if x.get("raise") == "error"), 20)

    def test_fontfaces(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.fontfaces_cases(random.Random("fontfaces-393"), tmp)
            self.check("fontfaces", cases)
            py, _ = run_both(cases)
        lines = [json.loads(x) for x in py.stdout.splitlines()]
        fonts = [x["ok"] for x, c in zip(lines, cases) if c["fn"] == "fontfaces.font" and "ok" in x]
        self.assertGreater(sum(1 for x in fonts if isinstance(x, dict) and "upem" in x), 150)
        self.assertGreater(sum(1 for x, c in zip(lines, cases)
                               if c["fn"] == "fontfaces.font" and x.get("raise") == "FontError"), 15)
        # (a damaged table is FontError now, in the font's lookups too:
        # §408; before, struct.error escaped)
        self.assertEqual(sum(1 for x in lines if x.get("raise") == "error"), 0)
        self.assertGreater(sum(1 for x in fonts if isinstance(x, dict) and "damaged font" in json.dumps(
            [x.get("glyphs"), x.get("advances"), x.get("kerns")])), 30)
        faces = [x["ok"] for x, c in zip(lines, cases) if c["fn"] == "fontfaces.faces" and "ok" in x]
        self.assertGreater(sum(1 for x in faces if len(x["faces"].get("ok") or []) > 1), 40)
        self.assertGreater(sum(1 for x in faces if x["asked"]), 20)

    def test_psd(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.psd_cases(random.Random("psd-393"), tmp)
            self.check("psd", cases)
            py, _ = run_both(cases)
        lines = [json.loads(x) for x in py.stdout.splitlines()]
        docs = [x["ok"] for x in lines if isinstance(x.get("ok"), dict) and "records" in x["ok"]]
        self.assertGreater(len(docs), 300)
        self.assertGreater(sum(1 for x in docs if x["records"]), 200)
        self.assertGreater(sum(1 for x in lines if isinstance(x.get("ok"), dict) and x["ok"].get("class") == "PsdError"),
                           200)
        self.assertGreater(sum(1 for x in lines if isinstance(x.get("ok"), list)), 10)

    def test_splitdisc(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.splitdisc_cases(random.Random("splitdisc-393"), tmp)
            self.check("splitdisc", cases)
            py, _ = run_both(cases)
        lines = [json.loads(x) for x in py.stdout.splitlines()]
        plans = [x["ok"]["plan"] for x, c in zip(lines, cases) if c["fn"] == "splitdisc.plan" and "ok" in x]
        self.assertGreater(sum(1 for x in plans if x.get("cut", [None])[0] == "title"), 30)
        self.assertGreater(sum(1 for x in plans if x.get("cut", [None])[0] == "chapter"), 10)
        self.assertGreater(len({x.get("code") for x in plans}), 6)
        split = [x["ok"]["result"] for x, c in zip(lines, cases) if c["fn"] == "splitdisc.split"]
        done = [x["ok"] for x in split if "ok" in x and "discs" in x["ok"]]
        self.assertGreater(len(done), 20)
        self.assertGreater(sum(1 for x in done if x["cut"]["kind"] == "chapter"), 1)
        self.assertGreater(len({x["ok"].get("code") for x in split if "ok" in x}), 8)

    # -- step 6 (§409): each function's cases, those that ran and those refused

    def check6(self, module, least, folder=False):
        """check(module); then, per function, at least `least[fn]` = (ran,
        refused) of its cases (refused: an OncemoreError or an exception
        anywhere in what it printed)."""
        import random
        with tempfile.TemporaryDirectory() as tmp:
            make = rust_parity_cases.MODULES[module]
            rng = random.Random(f"{module}-393")
            cases = make(rng, tmp) if folder else make(rng)
            py = self.check(module, cases)
        counts = {}
        for case, line in zip(cases, py.stdout.decode().splitlines()):
            n = counts.setdefault(case["fn"], [0, 0])
            n['"error": {' in line or '"raise": ' in line] += 1
        for fn, (ran, refused) in least.items():
            got = counts.get(fn, [0, 0])
            self.assertGreaterEqual(got[0], ran, f"{fn} ran {got[0]}")
            self.assertGreaterEqual(got[1], refused, f"{fn} refused {got[1]}")

    def test_report(self):
        self.check6("report", {"report.reporter": (300, 80), "report.eta": (200, 0)})

    def test_scenes(self):
        self.check6("scenes", {"scenes.settings": (70, 250), "scenes.detect": (100, 200)})

    def test_avchd(self):
        self.check6("avchd", {"avchd.built": (400, 0), "avchd.name_of": (10, 4), "avchd.lay_out": (30, 0)},
                    folder=True)

    def test_isomake(self):
        self.check6("isomake", {"iso.command": (12, 12), "iso.entries": (20, 4), "iso.make": (70, 50)},
                    folder=True)

    def test_clips(self):
        self.check6("clips", {"clips.apply": (200, 30), "clips.keys": (70, 0), "clips.rate": (20, 0),
                              "clips.join_check": (40, 50)}, folder=True)

    def test_slideshow(self):
        self.check6("slideshow", {"slideshow.show": (0, 400), "slideshow.output_path": (30, 0),
                                  "slideshow.render": (40, 8), "slideshow.apply": (60, 4)}, folder=True)

    def test_videots(self):
        self.check6("videots", {"videots.ycc": (60, 4), "videots.clock": (50, 0), "videots.built": (350, 0)})

    def test_titlebuttons(self):
        self.check6("titlebuttons", {"titlebuttons.built": (400, 0)})

    def test_linkfx(self):
        self.check6("linkfx", {"linkfx.built": (70, 50)}, folder=True)

    def test_bdmenu(self):
        self.check6("bdmenu", {"bdmenu.built": (280, 20), "bdmenu.pixels": (120, 0)})

    def test_convertmenu(self):
        self.check6("convertmenu", {"convertmenu.convert": (40, 200), "convertmenu.page_ids": (40, 0),
                                    "convertmenu.convert_file": (3, 8)}, folder=True)

    def test_printables(self):
        self.check6("printables", {"printables.make": (120, 30), "printables.pdf": (12, 6),
                                   "printables.small": (0, 1)}, folder=True)

    def test_psdmenu(self):
        self.check6("psdmenu", {"psdmenu.parts": (150, 0), "psdmenu.import": (160, 40)}, folder=True)

    def test_refusals_are_compared(self):
        # every module's cases include inputs the code refuses (the error's
        # words are compared too), and the schema's cases invalid projects
        for module in ("schemalite", "navscript", "project", "uops", "templates", "encodepresets", "chapterfile",
                       "layerbreak"):
            py, _ = run_both(rust_parity_cases.cases(module))
            lines = [json.loads(x) for x in py.stdout.splitlines()]
            refused = sum(1 for x in lines if "raise" in x or (module == "schemalite" and x["ok"])
                          or '"raise"' in json.dumps(x))
            self.assertGreater(refused, 10, module)

    def test_rust_unit_tests(self):
        out = subprocess.run([CARGO, "test", "--release", "--quiet", "--manifest-path",
                              os.path.join(ROOT, "rust", "Cargo.toml")], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


# step 7e: the command line (DECISIONS §417)
@unittest.skipUnless(CARGO, "cargo is not installed")
class RustCommandLine(unittest.TestCase):
    """`oncemore-core cli` against `python -m oncemore`: the arguments of
    every command (help at many widths, usage and errors, the namespace),
    and the ported commands run in folders made from the same template
    (stdout, stderr, exit status and every file left)."""

    @classmethod
    def setUpClass(cls):
        import random
        from tests import rust_parity_cmdline
        cls.M = rust_parity_cmdline
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-parity-cli-")
        cls.rng = random.Random("cli-393")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def compare(self, cases):
        py, rs = run_both(cases)
        self.assertEqual(py.returncode, 0, py.stderr.decode())
        self.assertEqual(rs.returncode, 0, rs.stderr.decode())
        a, b = py.stdout.splitlines(), rs.stdout.splitlines()
        self.assertEqual((len(a), len(b)), (len(cases), len(cases)))
        for case, x, y in zip(cases, a, b):
            if x != y:
                self.fail(f"the implementations differ on {case['args'][0]}\n"
                          f"  Python: {x[:1500].decode()}\n  Rust:   {y[:1500].decode()}")
        return [json.loads(x)["ok"] for x in a]

    def test_arguments(self):
        cases = self.M.parse_cases(self.rng)
        self.assertGreater(len(cases), 4000)
        out = self.compare(cases)
        codes = [x["code"] for x in out]
        self.assertGreater(codes.count(0), 1500)       # parsed, or help printed
        self.assertGreater(codes.count(2), 1500)       # refused with usage and an error
        self.assertGreater(sum(1 for x in out if x["ns"]), 1000)
        self.assertGreater(sum(1 for x in out if x["out"].startswith("usage:")), 700)

    def test_ported_commands(self):
        cases = self.M.run_cases(self.rng, os.path.join(self.tmp, "run"))
        out = self.compare(cases)
        done = {}
        for c, x in zip(cases, out):
            cmd = next(w for w in c["args"][0] if not w.startswith("-"))
            done.setdefault(cmd, []).append(x["code"])
        for cmd in ("validate", "simulate", "convert-chapter-menu", "import-chapters", "export-chapters", "new",
                    "chapters", "contract"):
            self.assertIn(0, done[cmd], cmd)
        for cmd in ("validate", "simulate", "convert-chapter-menu", "import-chapters", "export-chapters"):
            self.assertIn(2, done[cmd], cmd)            # a project refused, its issues said
        self.assertGreater(sum(1 for x in out if x["code"] == 0 and '"event": "result"' in x["out"]), 50)
        # (files written: projects changed, chapter files, templates, new projects)
        self.assertGreater(sum(1 for c, x in zip(cases, out) if x["code"] == 0 and c["args"][0][0] in (
            "convert-chapter-menu", "import-chapters")), 30)

    def test_as_processes(self):
        # a few runs as the programs themselves: `python -m oncemore` and
        # `oncemore-core cli-as` this Python, with the real environment
        ver = ".".join(map(str, sys.version_info[:3]))
        folder = os.path.join(self.tmp, "proc")
        template = os.path.join(self.tmp, "proc-template")
        self.M.workspace(self.rng, template)
        runs = [["--version"], ["-h"], ["validate", "-h"], ["contract", "--json"], ["new", "--list-presets"],
                ["validate", "basic", "--no-media"], ["validate", "rich", "--no-media", "--json"],
                ["simulate", "basic", "--simple-layout", "--keys", "down,enter,menu"],
                ["export-chapters", "small", "--format", "ogm"], ["import-chapters", "small", "ch/plain.txt"],
                ["new", "made", "--preset", "home-movies", "--json"], ["validate", "missing", "--no-media"],
                ["build"], ["iso", "basic", "-o"], ["simulate", "--bogus"]]
        for argv in runs:
            got = []
            for cmd in ([sys.executable, "-m", "oncemore"], [BIN, "cli-as", ver]):
                shutil.rmtree(folder, ignore_errors=True)
                shutil.copytree(template, folder)
                env = dict(os.environ, COLUMNS="72", HOME=os.path.join(folder, "home"), PYTHONPATH=ROOT,
                           ONCEMORE_CONFIG=os.path.join(folder, "config"), ONCEMORE_FONT=os.path.join(
                               folder, "fonts", "good.ttf"))
                r = subprocess.run(cmd + argv, capture_output=True, cwd=folder, env=env)
                got.append((r.returncode, r.stdout, r.stderr, self.M._listing(folder)))
            self.assertEqual(got[0], got[1], argv)

    def test_not_ported_commands(self):
        # the commands whose work is not ported read their arguments in
        # full, then stop with a clear message and status 69
        for argv in self.M.not_ported_vectors(self.rng, self.tmp):
            for json_mode in (False, True):
                r = subprocess.run([BIN, "cli"] + argv + (["--json"] if json_mode else []), capture_output=True,
                                   text=True, cwd=self.tmp, env=dict(os.environ, COLUMNS="80"))
                self.assertEqual(r.returncode, 69, (argv, r.stderr))
                if json_mode:
                    line = json.loads(r.stdout)
                    self.assertEqual((line["event"], line["code"]), ("error", "not_ported"), argv)
                    self.assertIn("is not in the Rust core yet", line["message"])
                else:
                    self.assertIn("is not in the Rust core yet", r.stderr)
                    self.assertIn("python -m oncemore", r.stderr)
            # (and a bad argument is refused first, as Python refuses it)
            r = subprocess.run([BIN, "cli"] + argv + ["--no-such-option"], capture_output=True, cwd=self.tmp)
            self.assertEqual(r.returncode, 2, argv)


if __name__ == "__main__":
    unittest.main()
