"""The command line's parity cases (step 7e, DECISIONS §417): the cases,
and the Python side of the driver (tests/rust_parity_cli.py calls
parse_case and run_case).

"cli.parse": an argument vector, the terminal's width and the Python
that runs the test; make_parser().parse_args's namespace, or what it
printed (help, usage, errors) and its exit status. Every sub-command and
option, good and bad values, abbreviations, "--", missing and extra
arguments, and --help at many widths.

"cli.run": an argument vector run as `python -m oncemore` runs it, in a
folder made afresh from a template of projects (copies of examples/, the
parity tests' projects, the presets', broken ones, chapter files and
fonts), for the commands that are ported; its stdout, stderr, exit
status and every file left in the folder.
"""

import argparse
import contextlib
import copy
import hashlib
import io
import json
import os
import random
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def C(fn, *args):
    return {"fn": fn, "args": list(args)}


def _python():
    return list(sys.version_info[:3])


# -- the arguments ---------------------------------------------------------------------

def parsers():
    """[(the sub-command's words, its parser)], the top level first."""
    from oncemore import cli
    top = cli.make_parser()
    out = [([], top)]

    def walk(prefix, p):
        for a in p._actions:
            if isinstance(a, argparse._SubParsersAction):
                for n, sp in a.choices.items():
                    out.append((prefix + [n], sp))
                    walk(prefix + [n], sp)
    walk([], top)
    return out


GOOD = {"float": ["1", "2.5", "-3", "1e2", " 4 ", "1_0", "inf", "nan", "-0.5", "\u0663"],
        "int": ["0", "8080", "-1", "\u0663", " 7", "1_000", "99999999999999999999999"],
        "_layer_break_arg": ["auto", "none", "1234", "007"],
        "_copies_arg": ["1", "3", "0012"]}
BAD = {"float": ["abc", "", "1.2.3", "0x10", "1e", "--"],
       "int": ["1.5", "abc", "", "\u00b2", "0x1"],
       "_layer_break_arg": ["0", "x", "\u00b2", "-5", ""],
       "_copies_arg": ["0", "x", "\u00b2", "-1", ""]}
WORDS = ["p", "x.json", "dir", "a b", "-", "-5", "-.5", "-1e5", "--", "---x", "-x", "--bogus", "=", "\u00e9",
         "-\u00e9"]


def _values(a, rnd):
    if a.choices:
        first = list(a.choices)[0]
        return list(a.choices)[:2] + [rnd.choice(["bad", "", first.upper(), first[:2]])]
    if a.type is not None:
        n = a.type.__name__
        return rnd.sample(GOOD[n], 2) + [rnd.choice(BAD[n])]
    return ["v", rnd.choice(["", "a b", "-x", "-5", "\u00e9", "x=y", "--"])]


def _option_forms(a, rnd):
    out = []
    long = [o for o in a.option_strings if o.startswith("--")]
    short = [o for o in a.option_strings if not o.startswith("--")]
    if a.nargs == 0:
        out += [[o] for o in a.option_strings]
        if long:
            o = long[0]
            out += [[o[:rnd.randint(3, len(o))]], [o + "=1"], [o + "="]]
        if short:
            out += [[short[0] + "h"], [short[0] + "v"], [short[0] + "x"], [short[0] + "=x"]]
        return out
    for v in _values(a, rnd):
        out += [[o, v] for o in a.option_strings]
        if long:
            out += [[long[0] + "=" + v], [long[0][:rnd.randint(3, len(long[0]))], v]]
        if short:
            out.append([short[0] + v])
    out.append([a.option_strings[0]])
    return out


def vectors(rnd):
    """Argument vectors for every parser: help, bad options, the
    required ones missing, extra words, every option in every form."""
    out = []
    for prefix, p in parsers():
        pos = [a for a in p._actions if not a.option_strings]
        opts = [a for a in p._actions if a.option_strings]
        subs = [a for a in pos if isinstance(a, argparse._SubParsersAction)]
        out += [prefix, prefix + ["-h"], prefix + ["--help"], prefix + ["--h"], prefix + ["-h", "--bogus"],
                prefix + ["--bogus"], prefix + ["--bogus", "-h"]]
        if subs:
            names = list(subs[0].choices)
            out += [prefix + [n[:-1]] for n in names[:3]] + [prefix + ["--", names[0]],
                                                             prefix + [names[0].upper()]]
            continue
        base = [rnd.choice(["p", "proj", "x.json"]) for a in pos if a.nargs in (None, "+")]
        req = sum(([a.option_strings[0], "out"] for a in opts if a.required), [])
        out += [prefix + base + req, prefix + base, prefix + req, prefix + base + req + ["extra"],
                prefix + base + req + ["extra", "more"], prefix + ["--"] + base + req,
                prefix + base + ["--"] + req, prefix + req + base, ["--json"] + prefix + base + req,
                prefix + base + req + ["--json", "-v"], ["-v"] + prefix + base + req + ["--verbose", "--js"],
                prefix + base + req + ["--ver"], prefix + base + req + ["--version"],
                prefix + base + req + ["-vh"], prefix + base + req + ["-hv"]]
        for a in opts:
            for f in _option_forms(a, rnd):
                k = rnd.randint(0, 2)
                out.append(prefix + base + req + f if k == 0 else prefix + f + base + req if k == 1
                           else prefix + base[:1] + f + base[1:] + req)
        for o in sorted({o for a in opts for o in a.option_strings if o.startswith("--")}):
            for k in range(3, len(o)):
                out.append(prefix + base + req + [o[:k]] + (["1"] if rnd.random() < .5 else []))
        for _ in range(40):
            items = base + req + sum((rnd.choice(_option_forms(a, rnd))
                                      for a in rnd.sample(opts, min(len(opts), rnd.randint(0, 4)))), [])
            items += rnd.sample(WORDS, rnd.randint(0, 2))
            rnd.shuffle(items)
            out.append(list(prefix) + items)
    seen, uniq = set(), []
    for v in out:
        if tuple(v) not in seen:
            seen.add(tuple(v))
            uniq.append(v)
    return uniq


WIDTHS = [1, 5, 11, 20, 24, 25, 30, 40, 45, 55, 64, 70, 79, 80, 81, 100, 120, 150, 200]


def parse_cases(rnd):
    out = []
    for prefix, _ in parsers():
        for w in WIDTHS:
            out.append(C("cli.parse", prefix + ["--help"], w, _python()))
    for v in vectors(rnd):
        out.append(C("cli.parse", v, rnd.choice([40, 64, 80, 80, 80, 100, 150]), _python()))
    return out


_PARSER = None


def parse_case(argv, columns, python):
    """make_parser().parse_args(argv) with $COLUMNS: {code, out, err, ns}."""
    global _PARSER
    if _PARSER is None:
        from oncemore import cli
        _PARSER = cli.make_parser()        # (parse_args leaves it as it was)
    old = os.environ.get("COLUMNS")
    os.environ["COLUMNS"] = str(columns)
    out, err = io.StringIO(), io.StringIO()
    code, ns = 0, None
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                args = _PARSER.parse_args(argv)
                ns = {k: (v.__name__ if callable(v) else v) for k, v in vars(args).items()}
            except SystemExit as e:
                code = e.code
    finally:
        if old is None:
            os.environ.pop("COLUMNS", None)
        else:
            os.environ["COLUMNS"] = old
    return {"code": code, "out": out.getvalue(), "err": err.getvalue(), "ns": ns}


# -- the runs ----------------------------------------------------------------------------

def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(data, bytes) else "w"
    with open(path, mode, **({} if mode == "wb" else {"encoding": "utf-8"})) as f:
        if isinstance(data, (dict, list)):
            json.dump(data, f, indent=2, ensure_ascii=False)
        else:
            f.write(data)


CHAPTER_FILES = {
    "plain.txt": "00:00:00.000 Opening\n00:01:30.500 Act one\n00:05:00 Act two\n0:12:00.25 Finale\n",
    "times.txt": "0:00\n1:00\n2:30.5\n10:00\n",
    "ogm.txt": "CHAPTER01=00:00:00.000\nCHAPTER01NAME=Start\nCHAPTER02=00:02:00.000\nCHAPTER02NAME=Middle\n"
               "CHAPTER03=00:04:10.123\nCHAPTER03NAME=\u7d42\u308f\u308a\n",
    "chapters.xml": '<?xml version="1.0" encoding="UTF-8"?>\n<Chapters><EditionEntry>'
                    "<ChapterAtom><ChapterTimeStart>00:00:00.000000000</ChapterTimeStart><ChapterDisplay>"
                    "<ChapterString>One</ChapterString></ChapterDisplay></ChapterAtom>"
                    "<ChapterAtom><ChapterTimeStart>00:03:00.000000000</ChapterTimeStart><ChapterDisplay>"
                    "<ChapterString>Two</ChapterString></ChapterDisplay></ChapterAtom>"
                    "</EditionEntry></Chapters>\n",
    "broken.xml": "<Chapters><EditionEntry>",
    "empty.txt": "",
    "words.txt": "hello there\nnot a time\n",
    "late.txt": "00:00:00 A\n99:00:00 Far past the end\n",
    "unsorted.txt": "00:05:00 B\n00:01:00 A\n",
}


def workspace(rng, folder):
    """The template a run's folder is made from: {"projects": {name:
    data or None}, "chapter_files", "fonts"}."""
    from tests import rust_parity_cases as R
    from oncemore import presets
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    projects = {}
    for d in ("basic", "batch", "request"):
        shutil.copytree(os.path.join(ROOT, "examples", d), os.path.join(folder, d))
        p = os.path.join(folder, d, "project.oncemore.json")
        projects[d] = None
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                projects[d] = json.load(f)
    named = {"rich": R.RICH, "tight": R.TIGHT, "small": R.SMALL, "bluray": R.BLURAY, "angled": R.ANGLED}
    bd720 = copy.deepcopy(R.BLURAY)
    bd720["disc"]["bluray_video"] = "720"
    named["bd720"] = bd720
    for x in presets.list_presets():
        named["preset-" + x["id"]] = presets.project(x["id"])
    corpus = R._corpus()
    for k, e in enumerate(rng.sample(corpus, min(30, len(corpus)))):
        named[f"corpus{k}"] = e["data"]
    for k in range(6):
        m = copy.deepcopy(rng.choice([R.RICH, R.SMALL, R.BLURAY]))
        m["titles"][0]["chapters"] = rng.choice([["0:00", "0:10", "nope"], "x", [{"time": 5}]])
        named[f"invalid{k}"] = m
    for name, data in named.items():
        _write(os.path.join(folder, name, "project.oncemore.json"), data)
        projects[name] = data
    # a file of its own name, refused files, a folder without a project
    _write(os.path.join(folder, "named", "show.json"), R.SMALL)
    projects["named/show.json"] = R.SMALL
    _write(os.path.join(folder, "notjson", "project.oncemore.json"), "{ not json")
    _write(os.path.join(folder, "notutf8", "project.oncemore.json"), b"\xff\xfe{}")
    _write(os.path.join(folder, "list", "project.oncemore.json"), "[1, 2]")
    os.makedirs(os.path.join(folder, "empty"))
    for name in ("notjson", "notutf8", "list", "empty", "missing"):
        projects[name] = None
    _media(folder, projects)
    # an encode cache to show and clean, and project templates in $HOME's library (step 9c)
    _write(os.path.join(folder, "basic", ".oncemore-cache", "encode", "t1-abc.mpg"), b"x" * 3000)
    _write(os.path.join(folder, "basic", ".oncemore-cache", "encode", "notes.txt"), b"y" * 10)
    _write(os.path.join(folder, "basic", ".oncemore-cache", "proxy", "deep", "p.mp4"), b"z" * 5000)
    _templates(folder)
    for name, text in CHAPTER_FILES.items():
        _write(os.path.join(folder, "ch", name), text)
    _write(os.path.join(folder, "ch", "sjis.txt"), "00:00:00.000 \u958b\u6f14\n00:01:00.000 \u7b2c\u4e00\u90e8\n"
           .encode("shift_jis"))
    os.makedirs(os.path.join(folder, "ch", "folder.txt"))
    style = R.FACE_STYLES[1]
    _write(os.path.join(folder, "fonts", "good.ttf"), R._face_bytes(rng, "Parity Sans", *style))
    _write(os.path.join(folder, "fonts", "damaged.ttf"),
           R._damage_font(rng, R._face_bytes(rng, "Parity Serif", *style)))
    return {"projects": projects, "chapter_files": sorted(CHAPTER_FILES) + ["sjis.txt", "folder.txt", "gone.txt"],
            "fonts": ["fonts/good.ttf", "fonts/damaged.ttf", "fonts/gone.ttf"]}


def _templates(folder):
    """Project templates of "basic" and "rich" in the library a run's
    $HOME has (the platform's place for it)."""
    from oncemore import projecttemplates
    saved = {k: os.environ.get(k) for k in ("HOME", "ONCEMORE_TEMPLATES", "XDG_DATA_HOME")}
    os.environ["HOME"] = os.path.join(folder, "home")
    os.environ.pop("ONCEMORE_TEMPLATES", None)
    os.environ.pop("XDG_DATA_HOME", None)
    try:
        for name in ("basic", "rich"):
            path = os.path.join(folder, name, "project.oncemore.json")
            with open(path, encoding="utf-8") as f:
                projecttemplates.save(json.load(f), name.title(), os.path.dirname(path))
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _media(folder, projects):
    """Empty files where the projects name their media, so that a check
    with the files passes (a run's $HOME is the folder's "home")."""
    from oncemore.errors import ProjectError
    from oncemore.project import build_project
    saved = os.environ.get("HOME")
    os.environ["HOME"] = os.path.join(folder, "home")
    try:
        for name, data in projects.items():
            if not isinstance(data, dict):
                continue
            path = os.path.join(folder, name if name.endswith(".json") else
                                os.path.join(name, "project.oncemore.json"))
            for _ in range(3):
                try:
                    build_project(copy.deepcopy(data), path)
                    break
                except ProjectError as e:
                    made = 0
                    for i in e.issues:
                        m = i.get("message", "")
                        if m.startswith("file not found: "):
                            f = os.path.normpath(os.path.join(os.path.dirname(path),
                                                              os.path.expanduser(m[len("file not found: "):])))
                            if f.startswith(folder) and not os.path.exists(f):
                                _write(f, b"")
                                made += 1
                    if not made:
                        break
                except Exception:
                    break
    finally:
        if saved is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = saved


KEYS = ["up", "down", "left", "right", "enter", "menu", "title", "next", "prev", "play", "end", "timeout",
        "return", "angle", "1", "2", "9", "seek:5", "seek:600", "seek:x", "bogus", " enter ", "", "select:x"]


def _titles(data):
    return [t.get("id") for t in (data or {}).get("titles") or [] if isinstance(t, dict)] \
        if isinstance(data, dict) else []


def _ported(argv, data):
    """Whether the run is ported (else the Rust core stops with its
    NOT_PORTED status, compared apart)."""
    cmd = next((a for a in argv if not a.startswith("-")), None)
    if cmd == "simulate":
        titles = (data or {}).get("titles") or [] if isinstance(data, dict) else []
        return not any(isinstance(t, dict) and t.get("clips") for t in titles)       # (any layout: §430)
    if cmd == "export-chapters":
        titles = (data or {}).get("titles") or [] if isinstance(data, dict) else []
        return not any(isinstance(t, dict) and t.get("clips") for t in titles)
    return True


def run_vectors(rng, ws):
    """[(argv, the project's data or None)] for the ported commands."""
    projects = ws["projects"]
    names = sorted(projects)
    out = []

    def common(v):
        if rng.random() < 0.3:
            v = v + ["--json"]
        if rng.random() < 0.15:
            v = v + ["-v"]
        return v
    for name in names:
        data = projects[name]
        out.append((common(["validate", name, "--no-media"]), data))
        out.append((["validate", "--no-media", "--format", rng.choice(["dvd", "bluray", "web", "avchd"]), name],
                    data))
        if name.startswith("named/"):
            out.append((["validate", "--no-media", "named"], None))
        for _ in range(3):
            keys = ",".join(rng.choice(KEYS) for _ in range(rng.randint(0, 9)))
            titles = _titles(data)
            if titles and rng.random() < 0.3:
                keys += ",select:" + rng.choice(["play", "ch", "x"])
            out.append((common(["simulate", name, "--simple-layout", "--keys", keys]), data))
        for t in _titles(data)[:3] + ["nope"]:
            out.append((common(["convert-chapter-menu", name, "--title", str(t)]), data))
        titles = _titles(data)
        for _ in range(2):
            f = "ch/" + rng.choice(ws["chapter_files"])
            v = ["import-chapters", name, f]
            if titles and rng.random() < 0.7:
                v += ["--title", str(rng.choice(titles + ["nope"]))]
            if rng.random() < 0.4:
                v += ["--format", rng.choice(["auto", "text", "ogm", "xml"])]
            out.append((common(v), data))
        for _ in range(2):
            v = ["export-chapters", name]
            if titles and rng.random() < 0.7:
                v += ["--title", str(rng.choice(titles + ["nope"]))]
            if rng.random() < 0.4:
                v += ["--format", rng.choice(["text", "ogm", "xml"])]
            if rng.random() < 0.5:
                v += ["-o", rng.choice(["out.txt", "out.XML", "made/out.txt", "out dir.xml", "basic"])]
            out.append((common(v), data))
    for x in ["recital-dvd", "wedding-bluray", "concert-hifi-bluray", "concert-hifi-dvd", "home-movies", "nope"]:
        for _ in range(2):
            v = ["new", rng.choice(["fresh", "fresh/deeper", "basic", "empty", "a b"]), "--preset", x]
            for o, vals in (("--label", ["", "  ", "Show \u00e9", "X" * 40]), ("--standard", ["NTSC", "PAL"]),
                            ("--aspect", ["16:9", "4:3"])):
                if rng.random() < 0.4:
                    v += [o, rng.choice(vals)]
            if rng.random() < 0.3:
                v.append("--force")
            out.append((common(v), None))
    for folder in ["fresh", "basic", "empty", "made/deep", "basic/project.oncemore.json"]:
        for extra in ([], ["--force"], ["--label", " My Disc "], ["--standard", "PAL", "--aspect", "4:3"]):
            out.append((common(["new", folder] + extra), None))
    out += [(["new"], None), (["new", "--json"], None), (["new", "--list-presets"], None),
            (["new", "--list-presets", "--json"], None), (["new", ""], None)]
    for t in ["t.xlsx", "made/t.xlsx", "a b.xlsx", "it's.xlsx", "basic"]:
        out.append((common(["chapters", "--template", t]), None))
    # step 9c: the encode cache and the project templates (DECISIONS §430)
    for v in (["clean", "basic"], ["clean", "basic/project.oncemore.json"], ["clean", "rich"], ["clean", "empty"],
              ["clean", "missing"], ["cache"], ["cache", "basic"], ["cache", "rich"], ["cache", "empty"],
              ["cache", "--limit", "20"], ["cache", "--limit", "2.5", "basic"], ["cache", "--limit", "0"],
              ["cache", "--limit", "default"], ["cache", "--limit", "0.5"], ["cache", "--limit", "x"],
              ["cache", "--limit", "nan"], ["cache", "--clear"], ["cache", "--clear", "basic"],
              ["cache", "--limit", "30", "--clear", "basic"], ["template", "list"], ["template"],
              ["template", "save", "small", "Small one"], ["template", "save", "basic", "Basic"],
              ["template", "save", "missing", "X"], ["template", "save", "list", "X"],
              ["template", "save", "basic", "  "],
              ["template", "new", "basic", "fresh"], ["template", "new", "rich", "made/deep"],
              ["template", "new", "basic", "basic"], ["template", "new", "basic", "basic", "--force"],
              ["template", "new", "nope", "fresh"], ["template", "new", "../x", "fresh"],
              ["template", "rename", "basic", "Our basic"], ["template", "rename", "nope", "x"],
              ["template", "rename", "rich", "  "], ["template", "delete", "rich"], ["template", "delete", "nope"],
              ["template", "import", "small", "rich"], ["template", "import", "small", "rich", "--titles"],
              ["template", "import", "basic", "rich", "--disc", "--menus"],
              ["template", "import", "rich", "basic", "--titles", "--disc"],
              ["template", "import", "small", "nope"], ["template", "import", "missing", "basic"],
              ["template", "import", "notjson", "basic"]):
        out.append((common(v), None))
    out += [(["chapters"], None), (["chapters", "basic"], None), (["chapters", "--names", "x.csv"], None),
            (["chapters", "--json"], None), (["contract"], None), (["contract", "--json"], None)]
    return [(v, d) for v, d in out if _ported(v, d)]


def run_cases(rng, folder):
    """The "cli.run" cases, their template written in `folder`."""
    template = os.path.join(folder, "template")
    ws = workspace(rng, template)
    out = []
    for argv, _ in run_vectors(rng, ws):
        font = rng.choice([None, None] + ws["fonts"])
        env = {"columns": rng.choice([40, 80, 120]), "seed": rng.randint(0, 2 ** 31),
               "font": os.path.join(folder, "run", font) if font else None,
               "home": os.path.join(folder, "run", "home"), "config_dir": os.path.join(folder, "run", "config"),
               "cache": None, "cwd": os.path.join(folder, "run"), "template": template, "python": _python()}
        out.append(C("cli.run", argv, env))
    return out


def not_ported_vectors(rng, folder):
    """Runs the Rust core stops with NOT_PORTED, the arguments read in full."""
    # (simulate reads its project first: one with a title made of clips; §430)
    rich = os.path.join(folder, "np-space", "rich")
    if not os.path.isdir(rich):
        workspace(rng, os.path.join(folder, "np-space"))
    out = [["doctor"], ["init", "x"], ["testdisc", "x"], ["validate", "basic"], ["split-disc", "basic"],
           ["simulate", rich, "--simple-layout"], ["import-psd", "basic", "x.psd", "--menu", "m"], ["scenes", "x.mp4"], ["request", "r.json"], ["build", "basic", "-o", "out", "--at", "23:00"],
           ["export-mp4", "basic", "-o", "x.mp4"], ["iso", "basic", "-o", "x.iso", "--at", "23:00"],
           ["batch", "basic", "examples/batch/sessions.csv", "-o", "out"], ["queue", "basic", "batch"],
           ["burn", "x.iso"], ["transcode", "basic"], ["preview-menu", "basic", "-o", "x.png"],
           ["print-files", "basic", "-o", "out"], ["import-disc", "x.iso", "out"], ["gui", "--no-browser"],
           ["chapters", "basic", "--names", "x.csv"]]
    # (mcp runs since step 8d: tests/rust_mcp_parity.py, DECISIONS §422)
    return out


# -- the Python side of the driver -------------------------------------------------------

def _listing(root):
    out = {}
    for d, dirs, files in os.walk(root):
        dirs.sort()
        rel = os.path.relpath(d, root)
        for n in dirs:
            out[os.path.normpath(os.path.join(rel, n))] = "dir"
        for n in files:
            with open(os.path.join(d, n), "rb") as f:
                data = f.read()
            if n == "manifest.json":
                # (a project template's: the time it was saved, the clock's)
                data = re.sub(rb'"created": "[^"]*"', b'"created": "TIME"', data)
            out[os.path.normpath(os.path.join(rel, n))] = hashlib.sha256(data).hexdigest()
    return dict(sorted(out.items()))


def run_case(argv, env):
    """cli.main(argv) as `python -m oncemore` runs it, in env["cwd"] made
    from env["template"]: {code, out, err, files}. An error main() does not
    catch is said as the Rust core says it: its class and message after a
    traceback's first line (the frames are Python's own)."""
    from oncemore import cli, fontfaces, project
    cwd = env["cwd"]
    shutil.rmtree(cwd, ignore_errors=True)
    shutil.copytree(env["template"], cwd, symlinks=True)
    saved = dict(os.environ)
    old = os.getcwd()
    os.environ["COLUMNS"] = str(env["columns"])
    os.environ["HOME"] = env["home"]
    os.environ["ONCEMORE_CONFIG"] = env["config_dir"]
    for k, v in (("ONCEMORE_FONT", env.get("font")), ("ONCEMORE_CACHE", env.get("cache"))):
        if v:
            os.environ[k] = v
        else:
            os.environ.pop(k, None)
    random.seed(env["seed"])
    project._LABEL_FONTS.clear()
    fontfaces.font.cache_clear()
    out, err = io.StringIO(), io.StringIO()
    try:
        os.chdir(cwd)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli.main(argv)
            except SystemExit as e:
                code = e.code
            except Exception as e:
                err.write(f"Traceback (most recent call last):\n  (oncemore-core)\n{type(e).__name__}: {e}\n")
                code = 1
    finally:
        os.chdir(old)
        os.environ.clear()
        os.environ.update(saved)
    return {"code": code, "out": out.getvalue(), "err": err.getvalue(), "files": _listing(cwd)}


def cli_cases(rng, folder=None):
    """Every "cli.parse" case and the "cli.run" cases, their template in
    `folder` (a fixed temporary one when not given)."""
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-cli")
    return parse_cases(rng) + run_cases(rng, folder)
