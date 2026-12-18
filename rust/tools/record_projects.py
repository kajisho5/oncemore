"""Record the projects oncemore's own tests build, for the Rust parity cases.

    python rust/tools/record_projects.py [TEST_MODULE ...]
    python rust/tools/record_projects.py --each [SECONDS]

Runs the tests (all of them, or the modules named) with project._Builder
watched: every project a test builds, whatever builds it (build_project,
load_project, the command line, the app's server), is kept with what the
build asked of the file system (which of the files it names exist). Those
whose JSON is plain JSON are written, once each, to
tests/rust_parity_projects.json, which tests/rust_parity_cases.py reads.

The paths are made the same every run: the project's folder is /p, this
repository /repo, the home folder /home/u and any other temporary folder
/t/<n>. Nothing else is changed; the tests' results do not matter here.

--each runs every test module that builds a project in a process of its
own, stopped after SECONDS (default 120; the ones that encode take long,
and what they built by then is kept), and writes what they all built."""

import copy
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from oncemore import project  # noqa: E402

OUT = os.path.join(ROOT, "tests", "rust_parity_projects.json")
SEEN = []


def _plain(data):
    """The data if it is plain JSON (what json.load could have made), else None."""
    try:
        text = json.dumps(data, sort_keys=False)
    except (TypeError, ValueError):
        return None
    return data if json.loads(text) == data else None


def install():
    init, build, file = project._Builder.__init__, project._Builder.build, project._Builder.file

    def watched_init(self, data, path, base, check_files, slots=False):
        self._rec = {"data": copy.deepcopy(data), "path": os.path.abspath(path), "base": base,
                     "check_files": check_files, "slots": slots, "files": {}}
        init(self, data, path, base, check_files, slots)

    def watched_file(self, where, rel, kind="file"):
        if rel is not None and hasattr(self, "_rec"):
            p = os.path.normpath(os.path.join(self.base, os.path.expanduser(rel)))
            self._rec["files"][p] = "file" if os.path.isfile(p) else "dir" if os.path.exists(p) else None
        return file(self, where, rel, kind)

    def watched_build(self):
        rec = getattr(self, "_rec", None)
        if rec is not None:
            rec["fmt"] = self.fmt
            SEEN.append(rec)
        try:
            return build(self)
        finally:
            lines = os.environ.get("RECORD_LINES")
            if rec is not None and lines:
                r = rebase(rec)
                if r is not None:
                    with open(lines, "a", encoding="utf-8") as f:
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")

    project._Builder.__init__ = watched_init
    project._Builder.file = watched_file
    project._Builder.build = watched_build


def rebase(rec):
    """The record with its paths made the same every run, or None."""
    data = _plain(rec["data"])
    if data is None:
        return None
    home = os.path.expanduser("~")
    swaps = [(rec["base"], "/p"), (os.path.realpath(rec["base"]), "/p"), (ROOT, "/repo")]
    tmp = tempfile.gettempdir()
    others = {}

    def fix(s):
        for a, b in swaps:
            if a and a != "/":
                s = s.replace(a, b)
        s = re.sub(re.escape(tmp) + r"/[^/\"\\]+", lambda m: others.setdefault(m.group(0), f"/t/{len(others)}"), s)
        if home and home != "/":
            s = s.replace(home, "/home/u")
        return s

    text = fix(json.dumps(data, ensure_ascii=False))
    files = sorted(fix(p) for p, k in rec["files"].items() if k == "file")
    dirs = sorted(fix(p) for p, k in rec["files"].items() if k == "dir")
    facts = {"path": fix(rec["path"]), "files": files, "dirs": dirs, "home": "/home/u",
             "check_files": rec["check_files"], "slots": rec["slots"], "fmt": rec["fmt"]}
    return {"data": json.loads(text), "facts": facts}


def write(records):
    out, keys = [], set()
    for r in records:
        key = json.dumps(r, sort_keys=True)
        if key not in keys:
            keys.add(key)
            out.append(r)
    with open(OUT, "w", encoding="utf-8") as f:     # (a project a line)
        f.write("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in out)
                + "\n]\n")
    return out


def each(seconds):
    modules = sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(ROOT, "tests", "test_*.py"))
                     if re.search(r"build_project|load_project", open(p, encoding="utf-8").read()))
    with tempfile.TemporaryDirectory() as tmp:
        def run(m):
            lines = os.path.join(tmp, m + ".jsonl")
            try:
                subprocess.run([sys.executable, os.path.abspath(__file__), "tests." + m], cwd=ROOT,
                               env=dict(os.environ, RECORD_LINES=lines), timeout=seconds,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                pass
            return lines

        with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as pool:
            files = list(pool.map(run, modules))
        records = []
        for lines in files:
            if os.path.exists(lines):
                with open(lines, encoding="utf-8") as f:
                    records += [json.loads(x) for x in f if x.endswith("\n")]
    out = write(records)
    print(f"{len(modules)} modules, {len(records)} builds, {len(out)} projects written to "
          f"{os.path.relpath(OUT, ROOT)}")


def main(argv):
    if argv[:1] == ["--each"]:
        return each(int(argv[1]) if len(argv) > 1 else 120)
    install()
    loader = unittest.TestLoader()
    if argv:
        suite = unittest.TestSuite(loader.loadTestsFromName(n) for n in argv)
    else:
        suite = loader.discover(os.path.join(ROOT, "tests"), top_level_dir=ROOT)
    with open(os.devnull, "w") as null:
        unittest.TextTestRunner(stream=null, verbosity=0).run(suite)
    if os.environ.get("RECORD_LINES"):
        return
    out = write(r for r in map(rebase, SEEN) if r is not None)
    print(f"{len(SEEN)} builds, {len(out)} projects written to {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main(sys.argv[1:])
