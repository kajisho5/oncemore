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

Step 7a (§413): the core: tools (finding the programs and running them),
settings, captions, encode, later, contract and silencechapters; every
program run is recorded (its command, folder, environment and pipes) and
answered by the case, and what the run left in the case's folder compared.
Step 7b (§414): usertemplates and userstyles (libraries written for each
case: saved, listed, applied, deleted), discimage (udfkit's answers given),
discread (DVD-Video folders and ISO images made up, damaged ones too: read,
copied, imported), batch (session CSVs, the plan, and whole runs with the
build given and each image read back) and update (versions, addresses,
check and download with the replies given and each request recorded as
the curl command the port runs, and the settings of the check at start).

Without cargo the test is skipped, and the lpcmfix test without ffmpeg;
Step 7c (§415): the four disc libraries' Rust crates (rust/vendor) against
the vendored Python libraries, on the calls oncemore makes building the
test discs and the sample project as DVD and Blu-ray (recorded by
tests/rust_parity_libs.py, each replayed in Python and checked against
what the build made), calls changed to be refused, captions, the Blu-ray
navigation and the DVD command texts of the build's projects.

Step 8a (§419): menu, the menu renderer: projects built and drawn (layouts,
text, highlight and select masks, the ffmpeg commands, the pictures and
streams written), ffmpeg's and ffprobe's answers given by rule, the fonts
real files.
Step 8c (§421): web (the site and the MP4 export, ffmpeg recorded and
answered, with build.inspect and the menu renderer given by the case),
scaffold and testdisc (the folders init makes, the font list given),
projecttemplates (libraries saved, made projects, renamed, deleted),
clipboard (payloads pasted into projects, files linked) and buildqueue (the
queue run with each build given and its events recorded in order).

Without cargo the test is skipped, and the lpcmfix and libs tests without ffmpeg;
CI installs both on Ubuntu and macOS and fails if anything is skipped there.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.helpers import small_image

from tests import rust_parity_cases

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARGO = shutil.which("cargo")
BIN = None


def setUpModule():
    global BIN
    # (what 2.0 does otherwise for an old project too is left out: §491)
    os.environ["ONCEMORE_AS_1_6"] = "1"
    BIN = os.environ.get("ONCEMORE_RUST_BIN")       # (one built already: a developer's quick build)
    if BIN or not CARGO:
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


def tearDownModule():
    os.environ.pop("ONCEMORE_AS_1_6", None)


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
        # (a copy kept of the project file is named by the second it was made in, and that can differ)
        for r in (py, rs):
            r.stdout = re.sub(rb"/project-\d{8}-\d{6}(?=[-.])", b"/project-DATE-TIME", r.stdout)
        a, b = py.stdout.splitlines(), rs.stdout.splitlines()
        self.assertEqual(len(a), len(cases))
        self.assertEqual(len(b), len(cases))
        for case, x, y in zip(cases, a, b):
            if x != y:
                # (from a little before the first difference: a long answer
                # begins the same on both sides)
                k = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
                k = max(0, k - 200)
                self.fail(f"{module}: the implementations differ on\n  {json.dumps(case)[:500]}\n"
                          f"  Python, from {k}: {x[k:k + 500].decode('utf-8', 'replace')}\n"
                          f"  Rust, from {k}:   {y[k:k + 500].decode('utf-8', 'replace')}")
        # (the bytes, not only the lines: the same newlines, nothing after)
        self.assertEqual(py.stdout, rs.stdout)
        return py

    def test_disk_usage(self):
        # the disk itself, asked by statvfs (statfs on macOS): the same
        # total as Python's shutil.disk_usage, and free bytes no further than
        # what was written meanwhile (Python asks before and after; DECISIONS §439, §506)
        missing = ["/nothing/here", os.path.join(ROOT, "README.md", "x"), "/a\0b"]
        with tempfile.TemporaryDirectory() as tmp:
            def usage(folder):
                r = subprocess.run([BIN, "parity", os.path.join(tmp, f"{names[folder]}.json")], capture_output=True, check=True)
                return json.loads(r.stdout)["ok"]

            folders = ["/", os.path.realpath(tempfile.gettempdir()), ROOT, "/dev"]
            names = {folder: k for k, folder in enumerate(folders + missing)}
            for folder, k in names.items():         # (all written before the disk is asked)
                with open(os.path.join(tmp, f"{k}.json"), "w", encoding="utf-8") as f:
                    json.dump([{"fn": "space.disk_usage", "args": [folder]}], f)
            for folder in folders:
                for _ in range(50):                 # (other programs write to it too, and may delete)
                    before, rs, after = list(shutil.disk_usage(folder)), usage(folder), list(shutil.disk_usage(folder))
                    self.assertEqual(rs[0], before[0], folder)
                    if all(min(b, a) <= r <= max(b, a) for b, r, a in zip(before, rs, after)):
                        break
                else:
                    self.fail(f"{folder}: {rs} is not between {before} and {after}")
            for folder in missing:
                with self.assertRaises((OSError, ValueError)):
                    shutil.disk_usage(folder)
                self.assertIsNone(usage(folder), folder)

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

    def test_soundlevels(self):
        self.check6("soundlevels", {"soundlevels.command": (6, 0), "soundlevels.read": (100, 0)})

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

    # -- step 7a (§413): the core (tools, settings, captions, encode, later, contract,
    # silencechapters), each function's cases, those that ran and those refused

    def check7a(self, module, least, folder=False):
        self.check6(module, {f"{module}.{fn}": n for fn, n in least.items()}, folder=folder)

    def test_tools(self):
        self.check7a("tools", {"calls": (220, 36), "run": (64, 127), "token": (82, 13)}, folder=True)

    def test_settings(self):
        self.check7a("settings", {"calls": (130, 125)}, folder=True)

    def test_captions(self):
        self.check7a("captions", {"load": (40, 24), "inject_file": (10, 13)})

    def test_later(self):
        self.check7a("later", {"parse_at": (43, 48), "wait_until": (25, 22), "pause": (36, 11)})

    def test_contract(self):
        self.check7a("contract", {"contract": (48, 0)})

    def test_encode(self):
        self.check7a("encode", {
            "probe": (17, 78), "hdr": (32, 0), "stream_length": (32, 0), "rotation": (32, 0),
            "cut_off": (38, 0), "picture_length": (32, 0), "last_picture": (38, 0), "check_end": (100, 20),
            "chapters": (32, 0), "float": (32, 0), "ratio": (24, 7), "fit_geometry": (64, 0),
            "video_mode": (64, 0), "is_ivtc": (64, 0), "fill_crop": (64, 0), "pad_color": (64, 0),
            "title_fit": (64, 0), "tone_map_filter": (64, 0), "fit_filter": (64, 0), "is_film": (64, 0),
            "dvd_compliance": (64, 0), "source_video_bps": (64, 0), "still_input": (64, 0),
            "plan_bitrate": (34, 29), "peak_bitrate": (64, 0), "thread_args": (64, 0), "color_args": (64, 0),
            "stream_bits": (64, 0), "lpcm_reduces": (64, 0), "lpcm_plan": (64, 0), "lpcm_dither": (64, 0),
            "lpcm_filter": (64, 0), "copy_args": (64, 0), "audio_args": (64, 0), "limiter": (64, 0),
            "shift_filter": (59, 4), "loudnorm": (52, 11), "limited": (64, 0), "clip_fades": (64, 0),
            "key_frame_list": (64, 0), "sound_filters": (60, 3), "title_streams": (60, 3),
            "measure_loudness": (13, 34), "longest_gop": (48, 0), "audio_rates": (39, 8),
            "audio_graph": (96, 0), "clip_graph": (67, 28), "measure_clips": (48, 47), "sound_only": (88, 8),
            "video_args": (96, 0), "run_ffmpeg": (17, 54), "encode_title": (20, 108),
            "extract_thumbnail": (36, 4)}, folder=True)

    def test_silencechapters(self):
        self.check7a("silencechapters", {
            "silences": (24, 39), "check_edge": (21, 26), "edges": (19, 28), "ends_said": (48, 0),
            "act_starts": (48, 0), "clock": (48, 0), "clean": (32, 16), "sound_of": (28, 20),
            "stream_of": (48, 0), "check_no_attack": (20, 27), "page_ids": (48, 0), "is_page": (48, 0),
            "menu_options": (20, 27), "grid": (48, 0), "heading_of": (34, 13), "names_of": (48, 0),
            "label_font": (34, 13), "check_names": (29, 18), "heading_kept": (48, 0), "envelope": (48, 63),
            "correlate": (56, 0), "average": (56, 0), "marker_plays": (28, 28), "cut_marker": (12, 44),
            "check_sound": (20, 35), "plan": (17, 110), "menu": (51, 76), "retheme_all": (128, 0),
            "retheme": (128, 0), "relabel": (128, 0), "added": (128, 0), "route": (109, 18),
            "menu_id_for": (128, 0), "effects": (128, 0), "set_chapters": (120, 8), "apply": (39, 88)}, folder=True)

    # -- step 8b (DECISIONS §420): bluray and burn, the programs answered by the case
    # (step 7a's world), the bytes they read made by the case

    def test_bluray(self):
        self.check7a("bluray", {"calls": (700, 170), "world": (130, 180), "program": (200, 0),
                                "no_angles": (60, 0), "nav": (200, 120), "write_bdmv": (6, 20),
                                "scan_m2ts": (6, 30)}, folder=True)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_h264disc(self):
        """A copied picture's headers (§478): real streams of every kind of
        header, and the same streams with bytes of them changed."""
        import random
        rng = random.Random("h264disc-478")
        minor = [sys.version_info[1]]
        with tempfile.TemporaryDirectory() as tmp:
            cases = []

            def add(*call):
                cases.append({"fn": "bluray.calls", "args": minor + [[list(call)]]})
            for k, (size, x264) in enumerate((
                    ("320x192", "keyint=15:bframes=3:ref=4:weightp=2"),
                    ("320x192", "keyint=15:bframes=3:ref=4:direct=temporal:weightb=1"),
                    ("320x192", "keyint=15:cabac=0:bframes=2:slices=3"),
                    ("320x192", "keyint=15:open-gop=1:bframes=3:slices=4:aud=1:nal-hrd=vbr"),
                    ("320x192", "keyint=15:bframes=0:ref=1:cabac=0:8x8dct=1:cqm=jvt"),
                    ("320x192", "keyint=15:tff=1:bframes=2"),          # coded for fields already
                    ("320x192", "keyint=15:fake-interlaced=1:pic-struct=1"),
                    ("322x190", "keyint=15:bframes=1:vui=1:videoformat=ntsc:colorprim=bt709"),   # cropped
                    ("320x176", "keyint=15"))):                        # an odd number of rows
                # (through an MP4: a stream alone has no times for its B pictures)
                film, src, out = (os.path.join(tmp, f"{k}.{e}") for e in ("mp4", "h264", "m2ts"))
                run = [shutil.which("ffmpeg"), "-v", "error", "-y"]
                subprocess.run(run + ["-f", "lavfi", "-i", f"testsrc2=s={size}:r=30000/1001:d=1.2,noise=alls=9:allf=t,"
                                      "format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-threads", "1",
                                      "-maxrate", "3M", "-bufsize", "3M", "-x264-params", x264, film], check=True)
                subprocess.run(run + ["-i", film, "-c", "copy", "-bsf:v", "h264_mp4toannexb", src], check=True)
                subprocess.run(run + ["-i", film, "-c", "copy", "-streamid", "0:4113",
                                      "-muxrate", "20M", "-f", "mpegts", "-mpegts_m2ts_mode", "1", out], check=True)
                with open(src, "rb") as f:
                    es = f.read()
                with open(out, "rb") as f:
                    ts = f.read()
                head = es.index(b"\0\0\1\x67")
                for fields in (True, False):
                    for level in (40, 41):
                        add("rewrite", out, [30000, 1001], fields, level, rng.choice([192, 1000, 192 * 8192]))
                    add("why_not", es[:6000].hex(), [30000, 1001], fields)
                for _ in range(40):
                    bad = bytearray(es[:6000])
                    for _ in range(rng.choice([1, 1, 2, 5])):
                        # (from the parameter sets on: ffmpeg has x264's own words before them)
                        bad[head + rng.randrange(rng.choice([45, 45, 200]))] = rng.randrange(256)
                    add("why_not", bytes(bad).hex(), [30000, 1001], rng.random() < 0.8)
                for n in range(12):
                    bad = bytearray(ts)
                    for _ in range(rng.choice([1, 3, 20])):
                        at = rng.randrange(len(bad) // 192) * 192
                        bad[at + rng.choice([5, 6, 7, 8, 9, rng.randrange(8, 192)])] = rng.randrange(256)
                    path = os.path.join(tmp, f"{k}-{n}.m2ts")
                    with open(path, "wb") as f:
                        f.write(bad)
                    add("rewrite", path, [30000, 1001], True, 41, 192 * 8192)
            py = self.check("h264disc", cases)
        lines = [json.loads(x)["ok"][0] for x in py.stdout.decode().splitlines()]
        done = [x for x in lines if isinstance(x.get("ok"), dict)]
        self.assertGreater(len(done), 60)
        self.assertGreater(len({x["ok"]["sha256"] for x in done}), 40)
        self.assertGreater(len({x["ok"] for x in lines if isinstance(x.get("ok"), str)}), 8)    # (the reasons)

    def test_burn(self):
        self.check7a("burn", {"calls": (380, 12), "world": (200, 170)}, folder=True)
    # -- step 7b (DECISIONS §414) --

    def check7b(self, module, least):
        """check6(module, least, folder=True), and the lines Python printed."""
        import random
        with tempfile.TemporaryDirectory() as tmp:
            # (its real path: a pasted file is a link to one of these, and each
            # driver names its own folder "{root}" only as the case spells it)
            tmp = os.path.realpath(tmp)
            cases = rust_parity_cases.MODULES[module](random.Random(f"{module}-393"), tmp)
            py = self.check(module, cases)
        counts = {}
        lines = py.stdout.decode().splitlines()
        for case, line in zip(cases, lines):
            n = counts.setdefault(case["fn"], [0, 0])
            n['"error": {' in line or '"raise": ' in line] += 1
        for fn, (ran, refused) in least.items():
            got = counts.get(fn, [0, 0])
            self.assertGreaterEqual(got[0], ran, f"{fn} ran {got[0]}")
            self.assertGreaterEqual(got[1], refused, f"{fn} refused {got[1]}")
        return cases, [json.loads(x) for x in lines]

    # -- step 7c (§415): the library crates on the calls oncemore makes

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_libs(self):
        import random
        from tests import rust_parity_libs as libs
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.MODULES["libs"](random.Random("libs-415"), tmp)
            py = self.check("libs", cases)
            lines = [json.loads(x) for x in py.stdout.decode().splitlines()]
            # each recorded call replayed in Python makes what the build made
            wanted = 0
            for k in range(len(libs.BUILDS)):
                rec, wants = libs.recorded(os.path.join(tmp, f"rec-{k}"))
                self.assertGreaterEqual(len(rec), 3, f"build {k}")
                for case, want in zip(rec, wants):
                    got = lines[cases.index(case)]["ok"]
                    if isinstance(want, dict) and want.get("left", []) is None:
                        got, want = dict(got, left=None), want
                    self.assertEqual(got, want, f"{case['fn']}: {json.dumps(case)[:300]}")
                    wanted += 1
            self.assertGreater(wanted, 80)
        counts = {}
        for case, line in zip(cases, py.stdout.decode().splitlines()):
            n = counts.setdefault(case["fn"], [0, 0])
            n['"error": {' in line or '"raise": ' in line] += 1
        least = {"libs.vtskit.videots": (2, 6), "libs.vtskit.mux": (3, 0), "libs.vtskit.unit": (30, 5),
                 "libs.vtskit.scan": (6, 2), "libs.vtskit.lang": (2, 1), "libs.vtskit.disc": (100, 15),
                 "libs.udfkit.image": (15, 20), "libs.bdmvkit.ig": (6, 4), "libs.bdmvkit.patch": (5, 0),
                 "libs.bdmvkit.pgs": (30, 10), "libs.bdmvkit.m2ts": (8, 4), "libs.bdmvkit.program": (3, 2),
                 "libs.bdmvkit.navigation": (100, 0), "libs.dvdcc.captions": (25, 10),
                 # step 9a (§428): oncemore's own VIDEO_TS writer and title buttons
                 "libs.oncemore.videots": (18, 9), "libs.oncemore.buttons": (5, 3)}
        for fn, (ran, refused) in least.items():
            got = counts.get(fn, [0, 0])
            self.assertGreaterEqual(got[0], ran, f"{fn} ran {got[0]}")
            self.assertGreaterEqual(got[1], refused, f"{fn} refused {got[1]}")

    # -- step 8f (§423): captions and discimage on the crates, and the build
    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_build8f(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.MODULES["build8f"](random.Random("build8f-423"), tmp)
            py = self.check("build8f", cases)
        counts, ops = {}, {}
        for case, line in zip(cases, py.stdout.decode().splitlines()):
            n = counts.setdefault(case["fn"], [0, 0])
            n['"error": {' in line or '"raise": ' in line] += 1
            if case["fn"] == "dvdbuild.run" and "results" in json.loads(line).get("ok", {}):
                x = json.loads(line)["ok"]
                for op, r in zip(case["args"][0]["ops"], x["results"]):
                    o = ops.setdefault(op["op"], [0, 0])
                    o["ok" not in r] += 1
        for fn, (ran, refused) in {"hooks.udfkit.image": (10, 10), "hooks.dvdcc.captions": (25, 10),
                                   "dvdbuild.run": (150, 50)}.items():
            got = counts.get(fn, [0, 0])
            self.assertGreaterEqual(got[0], ran, f"{fn} ran {got[0]}")
            self.assertGreaterEqual(got[1], refused, f"{fn} refused {got[1]}")
        # (every step of the flow ran to its end and was refused, too)
        for op, (done, failed) in {"inspect": (40, 30), "build": (20, 5), "build_iso": (8, 3),
                                   "transcode": (4, 2), "encode_status": (8, 2), "script_issues": (3, 0)}.items():
            got = ops.get(op, [0, 0])
            self.assertGreaterEqual(got[0], done, f"{op} done {got[0]}")
            self.assertGreaterEqual(got[1], failed, f"{op} failed {got[1]}")
    # -- end of step 8f

    # -- step 9b (§429): the Blu-ray build, AVCHD, the Blu-ray image and split-disc
    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_build9b(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.MODULES["build9b"](random.Random("build9b-429"), tmp)
            py = self.check("build9b", cases)
        counts, ops = {}, {}
        for case, line in zip(cases, py.stdout.decode().splitlines()):
            n = counts.setdefault(case["fn"], [0, 0])
            n['"error": {' in line or '"raise": ' in line] += 1
            x = json.loads(line).get("ok", {})
            if isinstance(x, dict) and "results" in x:
                for op, r in zip(case["args"][0]["ops"], x["results"]):
                    o = ops.setdefault(op["op"], [0, 0])
                    o["ok" not in r] += 1
        got = counts.get("bdbuild.run", [0, 0])
        self.assertGreaterEqual(got[0], 90, f"bdbuild.run ran {got[0]}")
        self.assertGreaterEqual(got[1], 45, f"bdbuild.run refused {got[1]}")
        for op, (done, failed) in {"inspect": (15, 5), "build_bluray": (18, 20), "build_avchd": (2, 4),
                                   "build_bluray_iso": (7, 2), "transcode": (3, 6), "encode_status": (5, 5),
                                   "split": (2, 10)}.items():
            got = ops.get(op, [0, 0])
            self.assertGreaterEqual(got[0], done, f"{op} done {got[0]}")
            self.assertGreaterEqual(got[1], failed, f"{op} failed {got[1]}")
    # -- end of step 9b

    def test_usertemplates(self):
        cases, lines = self.check7b("usertemplates", {"usertemplates.run": (12, 80), "usertemplates.pure": (100, 4),
                                                      "usertemplates.library": (20, 0)})
        ops = [r for c, x in zip(cases, lines) if c["fn"] == "usertemplates.run" for r in x["ok"]["ops"]]
        self.assertGreater(sum(1 for r in ops if isinstance(r.get("ok"), dict) and "buttons" in r["ok"]), 20)

    def test_userstyles(self):
        cases, lines = self.check7b("userstyles", {"userstyles.run": (10, 50)})
        # (fonts saved with the bold or italic face found next to them)
        faces = [f for x in lines for f, _ in x["ok"]["files"]
                 if f.startswith("styles/") and "/files/Parity-" in f and "Regular" not in f and "withfont" not in f]
        self.assertGreater(len(faces), 5)

    def test_discimage(self):
        self.check7b("discimage", {"discimage.call": (35, 50)})

    def test_discread(self):
        cases, lines = self.check7b("discread", {"discread.read": (50, 60), "discread.copy": (25, 30),
                                                 "discread.import": (20, 50), "discread.frames": (25, 15)})
        text = json.dumps(lines)
        self.assertGreater(text.count('"audio_tracks"'), 10)
        self.assertGreater(text.count('"transcode": false'), 10)

    def test_batch(self):
        cases, lines = self.check7b("batch", {"batch.sessions": (20, 25), "batch.fill": (40, 0),
                                              "batch.case": (30, 60)})
        # (whole runs: every image built, read back and listed)
        self.assertGreater(sum(1 for x in lines if '"manifest"' in json.dumps(x)), 10)

    def test_update(self):
        cases, lines = self.check7b("update", {"update.version": (12, 2), "update.url": (25, 6),
                                               "update.mac_kind": (6, 0), "update.check": (30, 80),
                                               "update.download": (15, 60), "update.settings": (45, 35)})
        # every request is the curl command the port runs: macOS's curl,
        # HTTPS only (redirects followed by the port, not by curl), to an
        # address on GitHub's hosts, with urllib's 20 seconds
        from oncemore import update
        asked = [cmd for x in lines if isinstance(x.get("ok"), dict) for cmd in x["ok"].get("asked", [])
                 if cmd and cmd[0] == "/usr/bin/curl"]
        self.assertGreater(len(asked), 300)
        for cmd in asked:
            self.assertEqual(cmd[cmd.index("--proto") + 1], "=https")
            self.assertEqual(cmd[cmd.index("--connect-timeout") + 1], str(update.TIMEOUT))
            self.assertNotIn("-L", cmd)
            self.assertNotIn("--location", cmd)
            self.assertEqual(cmd[-2], "--url")
            self.assertTrue(update._allowed(cmd[-1]), cmd[-1])

    def test_only_update_runs_a_program(self):
        # (the crate reaches no network itself: update runs macOS's curl, and
        # only the GUI server listens, on 127.0.0.1; the programs are run in
        # these places alone, each counted: tools (7a), update (7b), the GUI
        # server's jobs, opener and ffmpeg (7d), the command line's font
        # list (7e) and the GUI's font family lookup, fc-list, for a saved
        # style (9c), and what shows a file in the Finder; children.rs starts
        # them all but those of a window (DECISIONS §417, §430, §498). The
        # question whether ffmpeg draws text goes through tools (§505)
        src = os.path.join(ROOT, "rust", "src")
        runs = {"update.rs": 1, "tools.rs": 1, "clirun.rs": 1, "gui/jobs.rs": 1, "gui/media.rs": 1, "gui/mod.rs": 1,
                "gui/sys.rs": 2}
        seen = {}
        for folder, _, names in os.walk(src):
            for name in sorted(names):
                path = os.path.join(folder, name)
                rel = os.path.relpath(path, src).replace(os.sep, "/")
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                if not rel.startswith("gui/"):
                    self.assertNotIn("std::net", text, rel)
                n = text.count("Command::new(")
                if n:
                    seen[rel] = n
                elif rel not in runs:
                    self.assertNotIn("process::Command", text, rel)
        self.assertEqual(seen, runs)
        with open(os.path.join(src, "gui", "mod.rs"), encoding="utf-8") as f:
            self.assertIn("127.0.0.1", f.read())

    # -- step 8a (DECISIONS §419): the menu renderer, built projects drawn in a world
    # whose ffmpeg answers by rule (gray frames, files written), fonts real files

    def test_menu(self):
        import random
        with tempfile.TemporaryDirectory() as tmp:
            cases = rust_parity_cases.MODULES["menu"](random.Random("menu-393"), tmp)
            py = self.check("menu", cases)
        counts, done = {}, {}
        for case, line in zip(cases, py.stdout.decode().splitlines()):
            n = counts.setdefault(case["fn"], [0, 0])
            n['"error": {' in line or '"raise": ' in line] += 1
            got = json.loads(line).get("ok")
            if case["fn"] == "menu.build" and isinstance(got, dict) and "result" in got:
                for op, r in zip(case["args"][5], got["result"]):
                    done.setdefault(op[0], [0, 0])["ok" not in r] += 1
        self.assertGreaterEqual(counts["menu.pure"][0], 250)
        self.assertGreaterEqual(counts["menu.build"][0], 90)
        self.assertGreaterEqual(counts["menu.build"][1], 200)
        # each of the builder's calls drawn to its end, and refused
        for op in ("prepare", "encode", "preview", "compose", "render_base", "layout", "glyphs", "image_mask",
                   "encode_transition", "state_canvas", "disc_font", "find_font", "check_element_fonts", "face_of"):
            self.assertGreaterEqual(done[op][0], 5, op)
            self.assertGreaterEqual(done[op][1], 1, op)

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
        # (they try the engine as it is, not as it answers beside Python)
        env = {k: v for k, v in os.environ.items() if k != "ONCEMORE_AS_1_6"}
        out = subprocess.run([CARGO, "test", "--release", "--quiet", "--manifest-path",
                              os.path.join(ROOT, "rust", "Cargo.toml")], capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


    # -- step 8c (§421): web, scaffold, testdisc, projecttemplates, clipboard, buildqueue

    @staticmethod
    def ok8c(line):
        return line["ok"]["result"].get("ok") if isinstance(line.get("ok"), dict) else None

    def test_web(self):
        cases, lines = self.check7b("web", {"web.pure": (120, 3), "web.encode_title": (50, 1),
                                            "web.encode_clip": (25, 1), "web.build_web": (45, 15),
                                            "web.export_mp4": (40, 12)})
        # (whole sites left: the player, disc.js and the encoded files)
        left = [x["ok"].get("left", []) for x in lines if isinstance(x.get("ok"), dict)]
        self.assertGreater(sum(1 for files in left if any(f[0].endswith("disc.js") for f in files)), 40)
        runs = [cmd for c, x in zip(cases, lines) if c["fn"] != "web.pure" for cmd in x["ok"]["runs"]]
        self.assertGreater(len(runs), 200)

    def test_scaffold(self):
        cases, lines = self.check7b("scaffold", {"scaffold.init": (28, 12), "scaffold.sample_project": (20, 0)})
        self.assertGreater(sum(1 for x in lines if '"media": [' in json.dumps(x)), 25)

    def test_testdisc(self):
        cases, lines = self.check7b("testdisc", {"testdisc.init": (30, 28), "testdisc.test_project": (20, 0),
                                                 "testdisc.checklist": (5, 0)})
        self.assertGreater(sum(1 for x in lines if "TEST-CHECKLIST.md" in json.dumps(x)), 30)

    def test_projecttemplates(self):
        cases, lines = self.check7b("projecttemplates", {"projecttemplates.run": (45, 80)})
        done = {}
        for case, x in zip(cases, lines):
            for op, r in zip(case["args"][3], self.ok8c(x)):
                n = done.setdefault(op[0], [0, 0])
                n["ok" not in r] += 1
        for op, least in {"save": 80, "new": 15, "rename": 20, "project": 25, "delete": 25, "import": 5,
                          "manifest": 25, "structure": 15, "made": 15}.items():
            self.assertGreaterEqual(done[op][0], least, op)
        for op in ("save", "new", "rename", "import", "manifest"):
            self.assertGreater(done[op][1], 5, op)

    def test_clipboard(self):
        cases, lines = self.check7b("clipboard", {"clipboard.free": (35, 0), "clipboard.paste": (35, 40),
                                                  "clipboard.read": (25, 8)})
        text = [json.dumps(x) for x in lines]
        self.assertGreater(sum(1 for t in text if '"linked": ["' in t), 6)
        self.assertGreater(sum(1 for t in text if '"link"' in t), 15)

    def test_buildqueue(self):
        cases, lines = self.check7b("buildqueue", {"buildqueue.run": (45, 30), "buildqueue.build_output": (40, 18),
                                                   "buildqueue.output_dir": (35, 0),
                                                   "buildqueue.output_name": (35, 0),
                                                   "buildqueue.output_of": (25, 0)})
        self.assertGreater(sum(json.dumps(x).count('"ok": true') for x in lines), 45)
    # -- end of step 8c

# -- step 7d: the GUI server's frame, both servers asked the same (DECISIONS §416) --
from tests.rust_gui_parity import RustGuiMedia, RustGuiParity  # noqa: E402,F401
# -- end of step 7d --
# -- step 8d: the MCP server, both fed the same sessions (DECISIONS §422) --
from tests.rust_mcp_parity import BackupsOfOneSecond, RustMcpParity  # noqa: E402,F401
# -- end of step 8d --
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
                    "chapters", "contract", "clean", "cache", "template"):
            self.assertIn(0, done[cmd], cmd)
        for cmd in ("clean", "cache", "template"):          # (and refused: step 9c)
            self.assertIn(1, done[cmd], cmd)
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

    def test_simulate_laid_out(self):
        # simulate without --simple-layout lays the menus out with the real
        # ffmpeg, as they will be drawn (menu.MenuBuilder; step 9c, §430)
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is not installed")
        ver = ".".join(map(str, sys.version_info[:3]))
        folder = os.path.join(self.tmp, "laid")
        template = os.path.join(self.tmp, "laid-template")
        import random
        rng = random.Random("laid-437")
        ws = self.M.workspace(rng, template)
        names = [n for n, data in sorted(ws["projects"].items())
                 if isinstance(data, dict) and not any(isinstance(t, dict) and t.get("clips")
                                                       for t in data.get("titles") or [])]
        shown = 0
        for name in names[:10] + ["basic"]:
            keys = ",".join(rng.choice(self.M.KEYS[:14]) for _ in range(rng.randint(1, 6)))
            for extra in ([], ["--json"]):
                got = []
                for cmd in ([sys.executable, "-m", "oncemore"], [BIN, "cli-as", ver]):
                    shutil.rmtree(folder, ignore_errors=True)
                    shutil.copytree(template, folder)
                    env = dict(os.environ, COLUMNS="72", HOME=os.path.join(folder, "home"), PYTHONPATH=ROOT,
                               ONCEMORE_CONFIG=os.path.join(folder, "config"), ONCEMORE_FONT=os.path.join(
                                   folder, "fonts", "good.ttf"))
                    r = subprocess.run(cmd + ["simulate", name, "--keys", keys] + extra, capture_output=True,
                                       cwd=folder, env=env)
                    got.append((r.returncode, r.stdout, r.stderr, self.M._listing(folder)))
                self.assertEqual(got[0], got[1], (name, keys, extra))
                shown += got[0][0] == 0
        self.assertGreater(shown, 6)

    def test_build_dvd(self):
        # step 10a (§435): `build` of a DVD runs in Rust on the real ffmpeg;
        # the test disc (menus, a motion menu, subtitles, buttons over a
        # title, 5.1) and the sample project, built by both, give the same
        # VIDEO_TS byte for byte
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is not installed")
        import hashlib
        ver = ".".join(map(str, sys.version_info[:3]))
        folder = os.path.join(self.tmp, "build")
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        env = dict(os.environ, PYTHONPATH=ROOT, HOME=os.path.join(folder, "home"),
                   ONCEMORE_CONFIG=os.path.join(folder, "config"))
        for make, extra in (("testdisc", ["--fast"]), ("init", [])):
            src = os.path.join(folder, make)
            r = subprocess.run([sys.executable, "-m", "oncemore", make, src] + (["--format", "dvd"] if make == "testdisc"
                                                                                else []),
                               capture_output=True, text=True, env=env, cwd=folder)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            got = []
            for k, cmd in enumerate(([sys.executable, "-m", "oncemore"], [BIN, "cli-as", ver])):
                out = os.path.join(folder, f"{make}-out{k}")
                r = subprocess.run(cmd + ["build", src, "-o", out, "--no-cache"] + extra, capture_output=True,
                                   text=True, env=env, cwd=folder)
                self.assertEqual(r.returncode, 0, (cmd, r.stdout[-2000:], r.stderr[-2000:]))
                vts = os.path.join(out, "VIDEO_TS")
                files = {}
                for n in sorted(os.listdir(vts)):
                    with open(os.path.join(vts, n), "rb") as f:
                        files[n] = hashlib.sha256(f.read()).hexdigest()
                got.append(files)
            self.assertGreater(len(got[0]), 4, make)
            self.assertEqual(got[0], got[1], make)

    def both_build(self, folder, src, argv, name, cache=False):
        """Runs `argv` with Python, then with the Rust command line; returns
        each side's output tree hashed (path: sha256). cache: each side its
        own cache folder (the link transitions are named by a key of each
        side's code)."""
        import hashlib
        ver = ".".join(map(str, sys.version_info[:3]))
        got = []
        for k, cmd in enumerate(([sys.executable, "-m", "oncemore"], [BIN, "cli-as", ver])):
            out = os.path.join(folder, f"{name}{k}")
            env = dict(os.environ, PYTHONPATH=ROOT, HOME=os.path.join(folder, "home"),
                       ONCEMORE_CONFIG=os.path.join(folder, "config"))
            if cache:
                env["ONCEMORE_CACHE"] = os.path.join(folder, f"cache-{name}{k}")
            r = subprocess.run(cmd + argv(out), capture_output=True, text=True, env=env, cwd=folder)
            self.assertEqual(r.returncode, 0, (cmd, r.stdout[-2000:], r.stderr[-2000:]))
            files = {}
            for d, dirs, names in os.walk(out):
                dirs[:] = sorted(x for x in dirs if x != ".work")
                for n in sorted(names):
                    with open(os.path.join(d, n), "rb") as f:
                        files[os.path.relpath(os.path.join(d, n), out)] = hashlib.sha256(f.read()).hexdigest()
            got.append(files)
        return got

    def test_build_bluray(self):
        # step 10b (§436): `build` of a Blu-ray and of an AVCHD folder runs in
        # Rust; the test disc (menus with a pop-up, a motion menu, subtitles,
        # buttons over a title) gives the same BDMV and CERTIFICATE files
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is not installed")
        folder = os.path.join(self.tmp, "build-bd")
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        env = dict(os.environ, PYTHONPATH=ROOT, HOME=os.path.join(folder, "home"),
                   ONCEMORE_CONFIG=os.path.join(folder, "config"))
        src = os.path.join(folder, "testdisc")
        r = subprocess.run([sys.executable, "-m", "oncemore", "testdisc", src, "--format", "bluray"],
                           capture_output=True, text=True, env=env, cwd=folder)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for fmt, index in (("bluray", os.path.join("BDMV", "index.bdmv")),
                           ("avchd", os.path.join("PRIVATE", "AVCHD", "BDMV", "INDEX.BDM"))):
            got = self.both_build(folder, src, lambda out: ["build", src, "-o", out, "--format", fmt,
                                                            "--no-cache", "--fast"], fmt)
            self.assertGreater(len(got[0]), 20, fmt)
            self.assertIn(index, got[0])
            self.assertEqual(got[0], got[1], fmt)

    def test_effects_and_iso(self):
        # step 10b (§436): a slideshow and link transitions made by oncemore
        # (slideshow.ensure, linkfx.render) on a DVD, and `iso` of a DVD and
        # of a Blu-ray. udfkit stamps an image with the time it is written,
        # so Python writes its image with the clock set to the Rust image's
        # date (read from its UDF Primary Volume Descriptor).
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is not installed")
        import datetime
        import struct
        from tests import test_link_effects
        folder = os.path.join(self.tmp, "build-fx")
        shutil.rmtree(folder, ignore_errors=True)
        src = os.path.join(folder, "fx")
        os.makedirs(src)
        test_link_effects.make(src)
        for n, lavfi in (("p1.png", "testsrc=s=640x480"), ("p2.png", "smptebars=s=800x600")):
            subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i", lavfi,
                            "-frames:v", "1", os.path.join(src, n)], check=True)
        path = os.path.join(src, "project.oncemore.json")
        with open(path) as f:
            data = json.load(f)
        data["titles"].append({"id": "show", "end_action": "menu:main", "slideshow": {
            "slides": [{"image": "p1.png", "duration": 2}, {"image": "p2.png", "duration": 2}],
            "transition": "dissolve"}})
        data["menus"][0]["buttons"].append({"id": "sh", "label": "SHOW", "x": 100, "y": 250,
                                            "action": "title:show"})
        with open(path, "w") as f:
            json.dump(data, f)
        got = self.both_build(folder, src, lambda out: ["build", src, "-o", out, "--format", "dvd",
                                                        "--no-cache", "--fast"], "dvd", cache=True)
        self.assertEqual(len(got[0]), 6)
        self.assertEqual(got[0], got[1])

        def image_date(image):
            with open(image, "rb") as f:
                for sector in range(16, 512):
                    f.seek(sector * 2048)
                    d = f.read(2048)
                    ident, = struct.unpack_from("<H", d, 0)
                    where, = struct.unpack_from("<I", d, 12)
                    if ident == 1 and where == sector:
                        y, mo, da, h, mi, se = struct.unpack_from("<HBBBBB", d, 378)
                        return datetime.datetime(y, mo, da, h, mi, se, tzinfo=datetime.timezone.utc)
            self.fail(f"no primary volume descriptor in {image}")

        fixed = ("import datetime as dt, runpy, sys, types\n"
                 "from oncemore._vendor.udfkit import dvd, bluray\n"
                 "at = dt.datetime.fromisoformat(sys.argv.pop(1))\n"
                 "class D(dt.datetime):\n"
                 "    @classmethod\n"
                 "    def now(cls, tz=None):\n"
                 "        return at\n"
                 "m = types.ModuleType('datetime'); m.__dict__.update(dt.__dict__); m.datetime = D\n"
                 "dvd.datetime = bluray.datetime = m\n"
                 "sys.argv[0] = 'oncemore'\n"
                 "runpy.run_module('oncemore', run_name='__main__', alter_sys=True)\n")
        # (the Blu-ray image of the project without its slideshow and link
        # transitions: their HD encodes differ from one Python build to the next)
        plain = os.path.join(folder, "plain")
        shutil.copytree(src, plain)
        bare = test_link_effects.project_data()
        for m in bare["menus"]:
            for b in m["buttons"]:
                b.pop("transition_effect", None)
                b.pop("transition_duration", None)
        with open(os.path.join(plain, "project.oncemore.json"), "w") as f:
            json.dump(bare, f)
        env = dict(os.environ, PYTHONPATH=ROOT, HOME=os.path.join(folder, "home"),
                   ONCEMORE_CONFIG=os.path.join(folder, "config"))
        ver = ".".join(map(str, sys.version_info[:3]))
        for fmt, project in (("dvd", src), ("bluray", plain)):
            images = []
            for k in (1, 0):
                image = os.path.join(folder, f"{fmt}{k}.iso")
                argv = ["iso", project, "-o", image, "--format", fmt, "--fast", "--no-cache"]
                if k:
                    cmd = [BIN, "cli-as", ver] + argv
                else:
                    cmd = [sys.executable, "-c", fixed, image_date(images[0]).isoformat()] + argv
                r = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=folder)
                self.assertEqual(r.returncode, 0, (fmt, k, r.stdout[-2000:], r.stderr[-2000:]))
                images.append(image)
            with open(images[0], "rb") as a, open(images[1], "rb") as b:
                self.assertTrue(a.read() == b.read(), fmt)

    # -- step 10c (§437): the commands that read media ------------------------------

    def media_space(self, name):
        """A folder with the sample project (basic/), a project to split
        and a few files the commands read, made by Python."""
        folder = os.path.join(self.tmp, name + "-template")
        os.makedirs(folder)
        env = dict(os.environ, PYTHONPATH=ROOT, HOME=os.path.join(folder, "home"),
                   ONCEMORE_CONFIG=os.path.join(folder, "config"))
        r = subprocess.run([sys.executable, "-m", "oncemore", "init", "basic"], capture_output=True, text=True,
                           env=env, cwd=folder)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return folder

    def left(self, folder):
        """The files left: a cached encode by its content (its name holds a
        hash of each side's own code), a disc image without its bytes (they
        hold the time it was written)."""
        from tests import rust_mcp_parity
        out = {}
        # (kept projects are numbered, oldest first: two of one second or of two are the same two)
        for path, h in rust_mcp_parity._listing(folder).items():
            m = re.match(r"cache/([^/]+)/(encode|slideshow|linkfx)/[^/]+(\.\w+)$", path)
            if path == "images/manifest.json":  # (the list of a batch: the clock's times, an image's hash)
                with open(os.path.join(folder, path)) as f:
                    h = re.sub(r"\d{4}-\d\d-\d\dT[^\"]*", "TIME", self.said(f.read()))
            if path.endswith(".mkv"):        # (ffmpeg writes a random id in each)
                h = os.path.getsize(os.path.join(folder, path))
            out[f"cache/{m[1]}/{m[2]}/{h}{m[3]}" if m else path] = "image" if path.endswith(".iso") else h
        return out

    @staticmethod
    def said(text):
        """What a run printed, without the progress (it is the clock's) and
        the name of a backup."""
        text = "".join(ln for ln in text.splitlines(True) if '"event": "progress"' not in ln)
        text = re.sub(r'(sha256"?:? "?)[0-9a-f]{64}', r"\1SHA", text)      # (of an image, stamped with its time)
        return re.sub(r"\.oncemore-backup/[^)\" ]+", ".oncemore-backup/NAME", text)

    def both_run(self, template, runs, extra_env=None):
        """Every run of `runs` (argument lists, one after the other in the
        same folder, a copy of `template`) with Python and with Rust: the
        status, the output and the files left are the same. Returns
        Python's (status, stdout, stderr) of each."""
        ver = ".".join(map(str, sys.version_info[:3]))
        folder = template[:-len("-template")]
        got = []
        for cmd in ([sys.executable, "-m", "oncemore"], [BIN, "cli-as", ver]):
            shutil.rmtree(folder, ignore_errors=True)
            shutil.copytree(template, folder)
            env = dict(os.environ, COLUMNS="80", PYTHONPATH=ROOT, HOME=os.path.join(folder, "home"),
                       ONCEMORE_CONFIG=os.path.join(folder, "config"),
                       ONCEMORE_CACHE=os.path.join(folder, "cache"))
            env.update(extra_env or {})
            side = []
            for argv in runs:
                r = subprocess.run(cmd + argv, capture_output=True, text=True, cwd=folder, env=env,
                                   stdin=subprocess.DEVNULL)
                side.append((r.returncode, self.said(r.stdout), self.said(r.stderr), self.left(folder)))
            got.append(side)
        differ = []
        for argv, a, b in zip(runs, *got):
            if a[:3] != b[:3]:
                differ.append(f"{argv}\n  Python: {a[:3]}\n  Rust:   {b[:3]}")
            elif a[3] != b[3]:
                files = sorted(k for k in set(a[3]) | set(b[3]) if a[3].get(k) != b[3].get(k))
                differ.append(f"{argv}: the files {files[:10]}")
        if differ:
            self.fail(f"{len(differ)} of {len(runs)} runs differ:\n" + "\n".join(d[:3000] for d in differ[:20]))
        return [x[:3] for x in got[0]]

    def test_media_commands(self):
        # doctor, init, testdisc, scenes, validate with its media, preview-menu,
        # print-files, split-disc, transcode, import-psd, chapters from
        # silences, and simulate and export-chapters for a title of clips
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is not installed")
        from tests import test_psdmenu
        ws = self.media_space("media")
        with open(os.path.join(ws, "basic", "design.psd"), "wb") as f:
            f.write(test_psdmenu.design())
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=440:d=30:r=48000,volume=0:enable='between(t,8,11)+between(t,18,22)'",
                        "-f", "lavfi", "-i", "testsrc=s=320x240:r=30000/1001:d=30", "-map", "1:v", "-map", "0:a", "-c:v", "mpeg2video",
                        "-c:a", "ac3", "-shortest", os.path.join(ws, "talks.mpg")], check=True)
        with open(os.path.join(ws, "names.txt"), "w") as f:
            f.write("Opening\nKeynote\nPanel\n")
        with open(os.path.join(ws, "basic", "project.oncemore.json")) as f:
            basic = json.load(f)
        source = os.path.join("..", "basic", basic["titles"][0]["source"])
        for name, data in (
                ("talk", {"version": 1, "disc": {"label": "TALK", "standard": "NTSC", "aspect": "4:3"},
                          "titles": [{"id": "all", "source": "../talks.mpg"}]}),
                ("clips", {"version": 1, "disc": {"label": "CLIPS", "standard": "NTSC", "aspect": "4:3", "first_play": "menu:m"},
                           "titles": [{"id": "all", "clips": [{"source": source}, {"source": source, "out": 3}],
                                       "end_action": "menu:m"}],
                           "menus": [{"id": "m", "buttons": [{"id": "p", "label": "PLAY", "x": 80, "y": 100,
                                                              "action": "title:all"}]}]})):
            os.makedirs(os.path.join(ws, name))
            with open(os.path.join(ws, name, "project.oncemore.json"), "w") as f:
                json.dump(data, f)
        shutil.copytree(os.path.join(ws, "basic"), os.path.join(ws, "wide"))
        with open(os.path.join(ws, "wide", "project.oncemore.json"), "w") as f:
            json.dump(dict(basic, disc=dict(basic["disc"], format="bluray")), f)
        both = lambda *a: [list(a), list(a) + ["--json"]]
        runs = (both("doctor") + both("init", "made") + both("init", "made", "--force", "--standard", "PAL")
                + [["testdisc", "disc"],
                                                 ["testdisc", "bd", "--format", "bluray", "--standard", "PAL", "--json"]]
                + both("scenes", "talks.mpg") + both("scenes", "none.mpg")
                + both("scenes", "basic/" + basic["titles"][0]["source"], "--sensitivity", "high")
                + both("validate", "basic") + both("validate", "clips") + both("validate", "basic", "--format", "bluray")
                + both("validate", "basic", "--format", "web") + both("validate", "wide")
                + both("validate", "basic", "--format", "avchd") + both("validate", "missing")
                + both("preview-menu", "basic", "-o", "m.png") + both("preview-menu", "basic", "-o", "m2.png",
                                                                     "--state", "select", "--outline")
                + both("preview-menu", "basic", "-o", "m.png", "--menu", "nope")
                + both("print-files", "basic") + both("print-files", "basic", "-o", "print", "--only", "label")
                + both("split-disc", "basic") + both("split-disc", "basic", "--even-if-fits")
                + both("simulate", "clips", "--keys", "enter,next,menu") + both("export-chapters", "clips")
                + both("import-psd", "basic", "design.psd", "--menu", "art", "--first-play")
                + both("import-psd", "basic", "none.psd", "--menu", "art")
                + both("chapters", "talk", "--names", "names.txt", "--silence", "2")
                + both("chapters", "talk", "--names", "names.txt", "--silence", "2", "--edge", "20")
                + both("chapters", "talk", "--names", "names.txt", "--title", "nope")
                + [["chapters", "talk", "--names", "names.txt", "--silence", "2", "--write"]]
                + both("transcode", "talk", "--status", "--fast") + both("transcode", "talk", "--fast")
                + both("transcode", "talk", "--status", "--fast")
                + [["transcode", "wide", "--fast"], ["transcode", "wide", "--status", "--fast", "--json"]])

        out = {}
        for argv, x in zip(runs, self.both_run(ws, runs)):
            out.setdefault(argv[0], []).append(x[0])
        for cmd in ("doctor", "init", "testdisc", "scenes", "validate", "preview-menu", "print-files", "split-disc",
                    "simulate", "export-chapters", "import-psd", "chapters", "transcode"):
            self.assertIn(0, out[cmd], (cmd, out[cmd]))

    def test_burn_commands(self):
        # burn with a fake burner on PATH that records its arguments (the
        # copies, a test write, several writers and the refusals)
        ws = os.path.join(self.tmp, "burner-template")
        bin_ = os.path.join(ws, "bin")
        os.makedirs(bin_)
        for name in ("hdiutil", "growisofs", "drutil"):
            with open(os.path.join(bin_, name), "w") as f:
                f.write(f"#!{sys.executable}\nimport os, sys\n"
                        f"with open(os.environ['HOME'] + '/../args.txt', 'a') as f:\n"
                        f"    print(*sys.argv[1:], file=f)\n")
            os.chmod(os.path.join(bin_, name), 0o755)
        os.makedirs(os.path.join(ws, "home"))
        small_image(os.path.join(ws, "disc.iso"))
        both = lambda *a: [list(a), list(a) + ["--json"]]
        dev = ["--device", "/dev/sr9"]
        runs = (both("burn", "disc.iso", *dev) + both("burn", "none.iso", *dev) + both("burn", "disc.iso", *dev, "--test")
                + both("burn", "disc.iso", *dev, "--speed", "4", "--at", "2020-01-01 00:00")
                + both("burn", "disc.iso", *dev, "--layer-break", "auto")
                + both("burn", "disc.iso", *dev, "--test", "--copies", "2")
                + both("burn", "disc.iso", *dev, "--auto") + both("burn", "disc.iso", *dev, "--copies", "2")
                + both("burn", "disc.iso", *dev, "--at", "late"))
        path = os.path.join(self.tmp, "burner", "bin") + os.pathsep + os.environ.get("PATH", "")
        out = self.both_run(ws, runs, {"PATH": path})
        self.assertEqual([x[0] for x in out[:2]], [0, 0], out[:2])
        self.assertIn(1, [x[0] for x in out])

    def test_no_free_space(self):
        # every command that checks the free space, on a disk said to be
        # full, and one with just enough: the warning (DECISIONS §439)
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is not installed")
        from tests.rust_gui_parity import full_disk
        ws = self.media_space("full")
        shutil.copytree(os.path.join(ws, "basic"), os.path.join(ws, "hd"))
        path = os.path.join(ws, "hd", "project.oncemore.json")
        with open(path) as f:
            data = json.load(f)
        with open(path, "w") as f:
            json.dump(dict(data, disc=dict(data["disc"], format="bluray")), f)
        both = lambda *a: [list(a), list(a) + ["--json"]]
        full = os.path.join(self.tmp, "full-python")
        out = self.both_run(ws, both("build", "basic", "-o", "o", "--fast") + both("iso", "basic", "-o", "x.iso", "--fast")
                            + both("transcode", "basic", "--fast") + both("export-mp4", "basic", "-o", "mp4", "--fast")
                            + both("build", "basic", "-o", "web", "--format", "web", "--fast")
                            + both("build", "basic", "-o", "bd", "--format", "bluray", "--fast")
                            + both("iso", "basic", "-o", "bd.iso", "--format", "bluray", "--fast")
                            + both("transcode", "hd", "--fast")
                            + both("queue", "basic"), full_disk(full, 1000))
        refused = [x for x in out if "not enough free space" in x[1] + x[2]]
        self.assertGreater(len(refused), 13, out)
        said = [json.loads(ln) for ln in out[5][1].splitlines()]
        needed = next(e["needed"] for e in said if e.get("problem") == "no_space")
        out = self.both_run(ws, both("transcode", "basic", "--fast")[1:], full_disk(full, needed + 1))
        self.assertEqual(out[0][0], 0, out)
        self.assertIn("little free space", out[0][1])

    def test_requests_and_queue(self):
        # request, build and iso from a build request (--request, --confirm,
        # --at), --format web, export-mp4, queue and import-disc
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is not installed")
        ws = self.media_space("requests")
        with open(os.path.join(ws, "basic", "project.oncemore.json")) as f:
            source = json.load(f)["titles"][0]["source"]
        with open(os.path.join(ws, "basic", "request.json"), "w") as f:
            json.dump({"schema": "oncemore/build-request@1", "format": "dvd", "label": "MEETING", "standard": "NTSC",
                       "aspect": "16:9", "menu": {"heading": "Annual Meeting", "chapters_label": "SESSIONS"},
                       "titles": [{"name": "Day 1", "source": source,
                                   "chapters": [{"time": 0, "name": "Opening"}, {"time": 2, "name": "Panel"}]}]}, f)
        os.makedirs(os.path.join(ws, "broken"))     # (a source that is no video: its build fails)
        with open(os.path.join(ws, "broken", "project.oncemore.json"), "w") as f:
            json.dump({"version": 1, "disc": {"label": "B", "standard": "NTSC", "aspect": "4:3"},
                       "titles": [{"id": "t", "source": "../basic/request.json"}]}, f)
        shutil.copytree(os.path.join(ROOT, "examples", "batch"), os.path.join(ws, "sessions"))
        os.makedirs(os.path.join(ws, "sessions", "media"))
        shutil.copy(os.path.join(ws, "basic", source), os.path.join(ws, "sessions", "media", "s1.mp4"))
        with open(os.path.join(ws, "one.csv"), "w") as f:
            f.write("name,label,speaker,talk,video\ns1,SESSION_1,Dr. Lee,Opening lecture,s1.mp4\n")
        asked = os.path.join("basic", "request.json")
        both = lambda *a: [list(a), list(a) + ["--json"]]
        first = self.both_run(ws, both("request", asked) + both("request", "none.json"))
        token = json.loads(first[1][1].splitlines()[-1])["confirm"]
        soon = ["--at", "2020-01-01 00:00"]
        runs = (both("build", "--request", asked, "-o", "o1") + both("build", "--request", asked, "--confirm", "x", "-o", "o1")
                + both("build", "basic", "--confirm", token, "-o", "o1") + both("build", "-o", "o1")
                + both("build", "basic", "-o", "o1", "--at", "never") + both("build", "basic", "-o", "o1", *soon)
                + [["build", "--request", asked, "--confirm", token, "-o", "o2", "--fast"],
                   ["iso", "--request", asked, "--confirm", token, "-o", "x.iso", "--fast", "--json"]]
                + both("build", "basic", "--format", "web", "-o", "web", "--fast")
                + both("export-mp4", "basic", "-o", "mp4", "--fast")
                + [["export-mp4", "basic", "-o", "one.mp4", "--joined", "--fast"],
                   ["export-mp4", "basic", "-o", "one.mp4", "--title", "nope"]]
                + both("queue", "basic", "none") + both("queue", "broken", "basic", "--kind", "folder", "--fast")
                + both("import-disc", "o2", "--list") + both("import-disc", "o2", "copy")
                + both("batch", "basic", "none.csv", "-o", "images") + both("batch", "sessions", "one.csv", "-o", "images",
                                                                            "--fast"))

        out = self.both_run(ws, runs)
        done = {}
        for argv, x in zip(runs, out):
            done.setdefault(argv[0], []).append(x[0])
        for cmd in ("build", "iso", "export-mp4", "import-disc"):
            self.assertIn(0, done[cmd], (cmd, done[cmd], out))
        self.assertEqual(done["queue"], [2, 2, 1, 1])


if __name__ == "__main__":
    unittest.main()
