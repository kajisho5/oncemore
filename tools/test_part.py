"""Run the test suite, or a part of it, several tests at a time (DECISIONS §445, §457).

    python tools/test_part.py <part> <parts> [--mac] [--list]
    python tools/test_part.py --no-skip <module>... [--list]
    python tools/test_part.py --slow [--changed | <module>...] [--list]
    python tools/test_part.py --engine <oncemore-core> [--slow | --mac] [<module>...] [--list]
    python tools/test_part.py --webkit [--engine <oncemore-core>] [--changed | <module>...] [--list]

The first form runs whole test files, as many at a time as the machine has
processors. CI's jobs run the parts at the same time. Every tests/test_*.py is
in exactly one part, but for tests/test_rust_parity.py, which has jobs of its
own where nothing may be skipped. `--mac` leaves out what only drives the app's
page in a browser: it gives the same on Linux, which runs it, and the nightly
run has it on a Mac too. Of a file with both, the classes that need no page are
run (§490).

The second form runs the tests of the modules one by one, several at a time,
and fails when one is skipped.

The third form runs the tests that drive the page with the app's answers late
and out of order, as on a busy machine (§460): a test that only passes on a
fast one fails here. `--changed` takes the test files changed since
origin/main. Those run once without the delay too, and when the app's page or
its server changed, so does every file that drives the page: a change there can
break a test of any age (§464). Before a push:

    python tools/test_part.py --slow --changed

The fourth form runs the files that start the app's server with the Rust engine
(rust/target/release/oncemore-core) in its place (§440). A test that changes or
looks at the inside of the Python server is skipped there and says so. The
files of what 2.0 added (tests/test_2_*.py, which need the engine; §491) are
among them, and nothing of theirs may be skipped. With `--slow` those alone run,
the app's answers late; with `--mac` those alone, their classes without the page.

The fifth form runs the files that drive the page in WebKit, which the Mac app
shows its page in, in Chromium's place (§506); with `--engine`, those that start
the app's server, on the Rust engine.

Every form gives the tests a temporary folder that is a link, as a Mac's is.

Without CI, run the whole suite with
`python -m unittest discover -s tests -t .`.
"""

import ast
import concurrent.futures
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALONE = "tests.test_rust_parity"
SLOW_MS = 700
# Started first, so that none of them is what everything waits for at the end
SLOW = ["tests." + m for m in (
    "test_e2e", "test_gui", "test_bughunt_168", "test_silencechapters", "test_easy_451",
    "test_mac_rust_engine", "test_testdisc", "test_hunt_179a", "test_menus_subs_197", "test_press_menus_485",
    "test_press_titles_485", "test_press_panels_485", "test_press_bluray_485")]
SLOW_TESTS = ("test_ported_commands", "test_libs", "test_arguments", "test_build_dvd",
              "test_build8f", "test_startup_options", "test_simulator_and_names")


def modules():
    return sorted("tests." + os.path.basename(p)[:-3]
                  for p in glob.glob(os.path.join(ROOT, "tests", "test_*.py")))


def browser_only(module):
    """A file that drives the page in a browser and has nothing of the Mac's own."""
    if module == "tests.test_gui":
        return False    # (the app's main paths stay on both systems)
    with open(os.path.join(ROOT, *module.split(".")) + ".py", encoding="utf-8") as fh:
        text = fh.read()
    return "playwright" in text and not re.search(r"darwin|hdiutil|sys\.platform|platform\.system", text)


PAGE = re.compile(r"playwright|chromium|new_page|TestGuiBrowser|press_all|\bself\.page\(")


def without_page(module):
    """The test classes of a file that drives the page which do not: their
    names, with a space between. A class drives it when its text names the
    browser, or something of the file that does (a helper, a base class)."""
    text = source(module)
    lines, parts = text.splitlines(), {}
    for node in ast.parse(text).body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.Assign)):
            first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
            for name in ([t.id for t in node.targets if isinstance(t, ast.Name)] if isinstance(node, ast.Assign)
                         else [node.name]):
                parts[name] = (isinstance(node, ast.ClassDef), "\n".join(lines[first - 1:node.end_lineno]))
    page = {k for k, (_, t) in parts.items() if PAGE.search(t)}
    more = page
    while more:
        words = re.compile(r"\b(?:%s)\b" % "|".join(re.escape(k) for k in page))
        more = {k for k, (_, t) in parts.items() if k not in page and words.search(t)}
        page |= more
    return " ".join(f"{module}.{k}" for k, (is_class, t) in parts.items()
                    if is_class and k not in page and "def test_" in t)


def part(n, of, mac=False):
    """What part `n` (1 to `of`) runs: the modules dealt out in turn, the slow
    ones first; on a Mac the classes without the page of those that drive it."""
    mods = [m for m in modules() if m != ALONE]
    mods = [m for m in SLOW if m in mods] + [m for m in mods if m not in SLOW]
    names = [without_page(m) if mac and browser_only(m) else m for m in mods]
    return [x for x in names if x][n - 1::of]


def tests_of(names):
    """Each test's id in the modules, the slow ones first."""
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    out = []

    def walk(suite):
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                walk(item)
            elif isinstance(item, unittest.loader._FailedTest):
                raise SystemExit(f"cannot load {item.id()}: {item._exception}")
            else:
                # (a test class of another file, imported by the module, is named there)
                out.append(item.id())
    walk(unittest.defaultTestLoader.loadTestsFromNames(list(names)))
    out = list(dict.fromkeys(out))
    return sorted(out, key=lambda t: t.rsplit(".", 1)[1] not in SLOW_TESTS)


def source(module):
    with open(os.path.join(ROOT, *module.split(".")) + ".py", encoding="utf-8") as fh:
        return fh.read()


def drives_page(module):
    # (self.page: tests/engine20.py's)
    return re.search(r"playwright|\bself\.page\(", source(module)) is not None


def changed_files(base="origin/main"):
    """The files that are not as in `base`, with those not committed yet."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, check=True, stdout=subprocess.PIPE, text=True).stdout
    fork = git("merge-base", base, "HEAD").strip()
    return set((git("diff", "--name-only", fork) + git("ls-files", "--others", "--exclude-standard")).split("\n")) - {""}


def changed(files):
    """The test files among them."""
    return [m for m in modules() if m.replace(".", "/") + ".py" in files and m != ALONE]


def reached(files):
    """The test files to run at normal speed for these changes: those changed,
    and all that drive the page when the page or its server changed."""
    # (in CI its other jobs run them)
    files = set(files)
    here = not os.environ.get("CI")
    page = here and any(f.startswith("oncemore/gui/") for f in files)
    mods = changed(files)
    # (and those that read a changed file by its name: a help page, a workflow,
    # a style; §477)
    read = {os.path.basename(f) for f in files if here and not f.endswith((".py", ".rs"))}
    mods += [m for m in modules() if m not in mods and m != ALONE and any(n in source(m) for n in read)]
    return mods + [m for m in modules() if page and m not in mods and m != ALONE and drives_page(m)]


def of_2_0(module):
    """A file of what 2.0 added: it needs the Rust engine (§491)."""
    return module.split()[0].startswith("tests.test_2_")


def asks_server(module):
    """A file whose tests start the app's server (tests.test_gui.GuiServer), or
    borrow the set-up of a file that does (twelve files were never run on the
    Rust engine for want of this; §506)."""
    text = source(module)
    lent = re.findall(r"^    setUp = (test_\w+)\.\w+\.setUp$", text, re.M) + re.findall(r"\((press_all)\.Pressed\b", text)
    return "GuiServer(" in text or any(asks_server("tests." + m) for m in lent)


def in_webkit(module):
    """A file that drives the page in the browser ONCEMORE_TEST_BROWSER names
    (TestGuiBrowser.launch): not one that starts a Chromium of its own."""
    return module != ALONE and drives_page(module) and (
        module == "tests.test_gui" or "chromium.launch" not in source(module))


def run(names, no_skip=False, workers=None, slow=0, engine=None, webkit=False):
    """Run each name by itself, several at a time; the names that failed.
    `slow`: the app's answers late by up to that many milliseconds.
    `engine`: the Rust engine's program, asked in the Python server's place.
    `webkit`: the page in WebKit."""
    top = tempfile.mkdtemp(prefix="om-")
    try:
        return _run(names, no_skip, workers, dict(
            os.environ, TMPDIR=linked(top), **({"ONCEMORE_TEST_SLOW": str(slow)} if slow else {}),
            **({"ONCEMORE_TEST_ENGINE": engine} if engine else {}),
            **({"ONCEMORE_TEST_BROWSER": "webkit"} if webkit else {})))
    finally:
        shutil.rmtree(top, ignore_errors=True)


def linked(top):
    """A temporary folder in `top` that is a link, as a Mac's is (/var is
    /private/var there): a test that takes the two paths for one, or for two,
    fails here and not only on a Mac (§479)."""
    os.mkdir(os.path.join(top, "real"))
    os.symlink("real", os.path.join(top, "tmp"))
    return os.path.join(top, "tmp")


def _run(names, no_skip, workers, env):
    def one(name):
        begun = time.monotonic()
        r = subprocess.run([sys.executable, "-m", "unittest", "-v", *name.split()], cwd=ROOT, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return name, r.returncode, r.stdout.decode("utf-8", "replace"), time.monotonic() - begun

    failed, begun = [], time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(workers or os.cpu_count() or 2) as pool:
        for job in concurrent.futures.as_completed([pool.submit(one, n) for n in names]):
            name, code, text, took = job.result()
            skipped = (no_skip or env.get("ONCEMORE_TEST_ENGINE") and of_2_0(name)) \
                and re.search(r"\.\.\. skipped|\bskipped=\d", text)
            print(f"===== {name} ({took:.0f} s)\n{text}", flush=True)
            if code or skipped or not re.search(r"^Ran [1-9]|^OK \(skipped", text, re.M):
                failed.append((name, "skipped" if skipped and not code else "failed", text))
    for name, why, text in failed:
        print(f"\n!!!!! {name} {why}\n{text}", flush=True)
    print(f"\n{len(names)} run in {time.monotonic() - begun:.0f} s, {len(failed)} failed"
          + "".join(f"\n  {n}: {w}" for n, w, _ in failed), flush=True)
    return [n for n, _, _ in failed]


def main(argv):
    args = [a for a in argv if a not in ("--list", "--mac", "--no-skip", "--slow", "--changed", "--engine", "--webkit")]
    no_skip = "--no-skip" in argv
    if "--webkit" in argv:
        engine = os.path.abspath(args.pop(0)) if "--engine" in argv and args else None
        mods = args or [m for m in (changed(changed_files()) if "--changed" in argv else modules())
                        if in_webkit(m) and (of_2_0(m) or asks_server(m) if engine else not of_2_0(m))]
        mods = [m for m in SLOW if m in mods] + [m for m in mods if m not in SLOW]
        if "--list" in argv:
            print("\n".join(mods))
            return 0
        if "--engine" in argv and not os.path.isfile(engine or ""):
            sys.exit(f"no engine: {engine}")
        print(f"in WebKit: {len(mods)} files", flush=True)
        return 1 if run(mods, engine=engine, webkit=True) else 0
    if "--engine" in argv:
        if not args:
            sys.exit(__doc__)
        slow, mac = "--slow" in argv, "--mac" in argv
        engine, mods = os.path.abspath(args[0]), args[1:] or [
            m for m in modules() if of_2_0(m) or asks_server(m) and not slow and not mac]
        mods = [m for m in SLOW if m in mods] + [m for m in mods if m not in SLOW]
        if mac:
            mods = [x for x in map(without_page, mods) if x]
        if slow:
            mods = tests_of([m for m in mods if drives_page(m)])
        if "--list" in argv:
            print("\n".join(mods))
            return 0
        if not os.path.isfile(engine):
            sys.exit(f"no engine: {engine}")
        return 1 if run(mods, engine=engine, slow=SLOW_MS if slow else 0) else 0
    if "--slow" in argv:
        files = changed_files() if "--changed" in argv else set()
        mods = changed(files) if "--changed" in argv else args or modules()
        late = tests_of([m for m in mods if m != ALONE and drives_page(m)])
        whole = reached(files)
        whole = [m for m in SLOW if m in whole] + [m for m in whole if m not in SLOW]
        if "--list" in argv:
            print("\n".join(late + whole))
            return 0
        print(f"answers up to {SLOW_MS} ms late: {len(late)} tests", flush=True)
        failed = run(late, slow=SLOW_MS)
        if whole:
            print(f"at normal speed: {len(whole)} files", flush=True)
            failed += run(whole)
        return 1 if failed else 0
    if no_skip:
        if not args:
            sys.exit(__doc__)
        names = tests_of(args)
    else:
        if len(args) != 2 or not all(a.isdigit() for a in args) or not 1 <= int(args[0]) <= int(args[1]):
            sys.exit(__doc__)
        names = part(int(args[0]), int(args[1]), "--mac" in argv)
    if "--list" in argv:
        print("\n".join(names))
        return 0
    if not names:
        sys.exit("no tests to run")
    return 1 if run(names, no_skip) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
