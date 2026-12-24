"""Run the test suite, or a part of it, several tests at a time (DECISIONS §445, §457, §530).

    python tools/test_part.py <part> <parts> [--mac] [--list]
    python tools/test_part.py --no-skip <module>... [<part> <parts>] [--list]
    python tools/test_part.py --slow [--changed | <module>...] [<part> <parts>] [--list]
    python tools/test_part.py --engine <oncemore-core> [--slow | --mac] [<module>...] [<part> <parts>] [--list]
    python tools/test_part.py --webkit [--engine <oncemore-core>] [--changed | <module>...] [<part> <parts>] [--list]
    python tools/test_part.py --on-mac <oncemore-core> [--changed] [--page] <part> <parts> [--list]

The first form runs the test files, as many at a time as the machine has
processors. CI's jobs run the parts at the same time. Every tests/test_*.py is
in exactly one part, but for tests/test_rust_parity.py, which has jobs of its
own where nothing may be skipped. `--mac` leaves out what only drives the app's
page in a browser: it gives the same on Linux, which runs it, and the nightly
run has it on a Mac too. Of a file with both, the classes that need no page are
run (§490).

The parts take about as long as each other: they are dealt out by the seconds
of TIMES, and a file that takes long is run in pieces, each with some of its
tests, on more than one machine if need be (§530). Every other form takes
`<part> <parts>` at its end for the same.

`--on-mac` is all that CI runs on a Mac, dealt out together, as GitHub runs five
Mac jobs at a time at most: the files as with `--mac` (with `--page` whole),
tests/test_rust_parity.py with no skip, what 2.0 added on the engine, and the
page in WebKit on the engine (`--changed`: of the files changed). The last part
is that of the job that has made the app before, and gets as much less (APP).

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
import functools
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
# The seconds a test file takes in CI (Linux, one of four at a time), those of a
# minute and more, and the tests of tests/test_rust_parity.py that take long. They need
# not be exact: the longest are started first, and the parts dealt out by them.
TIMES = {
    "test_gui": 1058, "test_press_menus_485": 688, "test_e2e": 488, "test_press_bluray_485": 382,
    "test_press_panels_485": 379, "test_press_titles_485": 372, "test_bughunt_168": 350, "test_silencechapters": 296,
    "test_testdisc": 179, "test_hunt_179a": 172, "test_late_462": 156, "test_easy_451": 136, "test_app_289": 130,
    "test_media_basics": 130, "test_app_168": 126, "test_app_round5": 113, "test_mac_rust_engine": 107,
    "test_menu_still_return": 106, "test_classic_drag": 105, "test_audit_263": 98, "test_app_338": 97,
    "test_confirms_330": 97, "test_angles_gui": 94, "test_menus_subs_197": 89, "test_chapters_bugcheck": 87,
    "test_hunt_170": 84, "test_app_281": 80, "test_app_279": 72, "test_app_167": 72, "test_job_control": 72,
    "test_audit_259": 65, "test_app_285": 64, "test_longshow": 64, "test_app_322": 61, "test_bluray": 60,
    # tests/test_rust_parity.py
    "test_media_commands": 276, "test_build_dvd": 235, "test_libs": 201, "test_requests_and_queue": 194,
    "test_build_bluray": 169, "test_ported_commands": 164, "test_builds_and_queue": 146, "test_simulator_and_names": 132,
    "test_arguments": 117, "test_build8f": 115, "test_media_tools": 80, "test_folders_and_exports": 73}
OTHER = 15      # of a file that is not named there
PIECE = 120     # of a file that takes longer, the pieces it is run in
APP = 1200      # of tests, that a Mac could have run while it made and tried the app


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


def seconds(name):
    """How long a module, or a test of one, takes: TIMES' word for it."""
    for word in reversed(name.split()[0].split(".")):
        if word in TIMES:
            return TIMES[word]
    return OTHER


def pieces(module, names=None):
    """A test file as it is run: [(seconds, the names given to unittest)]. One
    of more than PIECE seconds is several, each with some of its tests; what a
    class makes once for all its tests (setUpClass) is made once: such a class
    is in one piece. `names`: only these classes of it."""
    whole, took = names or module, seconds(module)
    count = -(-took // PIECE)
    if count < 2 or names and browser_only(module):
        return [(OTHER if names else took, whole)]
    own = [c for c, once in classes(module).items() if once]
    units = []
    for test in tests_of(whole.split()):
        home = next((f"{module}.{c}" for c in own if test.startswith(f"{module}.{c}.")), test)
        if home not in units:
            units.append(home)
    count = min(count, len(units))
    return [(took / count, " ".join(units[k::count])) for k in range(count)]


def classes(module):
    """{the name of a test class in the file: does it make something once for
    all its tests (its own setUpClass, or one of a class of the file)}"""
    found = {n.name: n for n in ast.parse(source(module)).body if isinstance(n, ast.ClassDef)}

    def once(node):
        return any(isinstance(x, ast.FunctionDef) and x.name == "setUpClass" for x in node.body) or any(
            once(found[b.id]) for b in node.bases if isinstance(b, ast.Name) and b.id in found)
    return {name: once(node) for name, node in found.items()}


def dealt(units, n=1, of=1, busy=0):
    """Part `n` (1 to `of`) of [(seconds, name)]: each goes, the longest first,
    to the part that has least to do. `busy`: what the last one has already."""
    parts = [[busy if of > 1 and k == of - 1 else 0, k, []] for k in range(of)]
    for took, name in sorted(units, key=lambda u: -u[0]):
        least = min(parts, key=lambda p: p[:2])
        least[0] += took
        least[2].append(name)
    return parts[n - 1][2]


@functools.lru_cache(maxsize=None)
def suite(mac=False):
    """Every test file but ALONE, as it is run (pieces); on a Mac the classes
    without the page of the files that drive it."""
    units = []
    for m in modules():
        names = without_page(m) if mac and browser_only(m) else m
        if m != ALONE and names:
            units += pieces(m, names if names != m else None)
    return units


def part(n, of, mac=False):
    """What part `n` (1 to `of`) runs."""
    return dealt(suite(mac), n, of)


def on_mac(engine, n, of, page=False, only=None):
    """[(name, how)] of part `n` of all that runs on a Mac (`how`: run's words).
    `page`: with the files that only drive the page, in Chromium. `only`: these
    files alone in WebKit."""
    def units(names, **how):
        return [(took, (name, tuple(how.items()))) for m in names for took, name in (pieces(m) if " " not in m else [(OTHER, m)])]
    new = [m for m in modules() if of_2_0(m)]
    # (the site's pages only in WebKit: the Chromium that comes with the Macs' Playwright plays no H.264; §562)
    all_ = [(took, (name, ())) for took, name in suite(not page) if not (page and of_the_site(name))]
    all_ += [(seconds(t), (t, (("no_skip", True),))) for t in tests_of([ALONE])]
    all_ += units([x for x in map(without_page, new) if x], engine=engine)
    all_ += units([m for m in (modules() if only is None else only) if in_webkit(m) and (of_2_0(m) or asks_server(m) or of_the_site(m))],
                  engine=engine, webkit=True)
    return [(name, dict(how)) for name, how in dealt(all_, n, of, APP)]


def tests_of(names):
    """Each test's id in the modules, those that take long first."""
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
    return sorted(out, key=lambda t: -TIMES.get(t.rsplit(".", 1)[1], 0))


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
    if os.environ.get("CI"):
        return []       # (its other jobs run every file)
    files = set(files)
    page = any(f.startswith("oncemore/gui/") for f in files)
    mods = changed(files)
    # (and those that read a changed file by its name: a help page, a workflow,
    # a style; §477)
    read = {os.path.basename(f) for f in files if not f.endswith((".py", ".rs"))}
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


def of_the_site(module):
    """The pages of the site (§560): they ask no engine for anything, and are read on an iPhone, whose browsers are
    all WebKit."""
    return module.split()[0].startswith("tests.test_site_")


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
    how = dict(no_skip=no_skip, slow=slow, engine=engine, webkit=webkit)
    return run_each([(name, how) for name in names], workers)


def run_each(units, workers=None):
    """`run` for [(name, its own words)]."""
    top = tempfile.mkdtemp(prefix="om-")
    try:
        return _run(units, workers, dict(os.environ, TMPDIR=linked(top)))
    finally:
        shutil.rmtree(top, ignore_errors=True)


def linked(top):
    """A temporary folder in `top` that is a link, as a Mac's is (/var is
    /private/var there): a test that takes the two paths for one, or for two,
    fails here and not only on a Mac (§479)."""
    os.mkdir(os.path.join(top, "real"))
    os.symlink("real", os.path.join(top, "tmp"))
    return os.path.join(top, "tmp")


def _run(units, workers, base):
    def one(name, how):
        begun, env = time.monotonic(), dict(base)
        if how.get("slow"):
            env["ONCEMORE_TEST_SLOW"] = str(how["slow"])
        if how.get("engine"):
            env["ONCEMORE_TEST_ENGINE"] = how["engine"]
        if how.get("webkit"):
            env["ONCEMORE_TEST_BROWSER"] = "webkit"
        r = subprocess.run([sys.executable, "-m", "unittest", "-v", *name.split()], cwd=ROOT, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        no_skip = how.get("no_skip") or env.get("ONCEMORE_TEST_ENGINE") and of_2_0(name)
        said = " in WebKit" if how.get("webkit") else " on the engine" if how.get("engine") else ""
        return name + said, no_skip, r.returncode, r.stdout.decode("utf-8", "replace"), time.monotonic() - begun

    failed, begun = [], time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(workers or os.cpu_count() or 2) as pool:
        for job in concurrent.futures.as_completed([pool.submit(one, *u) for u in units]):
            name, no_skip, code, text, took = job.result()
            skipped = no_skip and re.search(r"\.\.\. skipped|\bskipped=\d", text)
            print(f"===== {name} ({took:.0f} s)\n{text}", flush=True)
            if code or skipped or not re.search(r"^Ran [1-9]|^OK \(skipped", text, re.M):
                failed.append((name, "skipped" if skipped and not code else "failed", text))
    for name, why, text in failed:
        print(f"\n!!!!! {name} {why}\n{text}", flush=True)
    print(f"\n{len(units)} run in {time.monotonic() - begun:.0f} s, {len(failed)} failed"
          + "".join(f"\n  {n}: {w}" for n, w, _ in failed), flush=True)
    return [n for n, _, _ in failed]


def main(argv):
    args = [a for a in argv if a not in ("--list", "--mac", "--no-skip", "--slow", "--changed", "--engine", "--webkit",
                                         "--on-mac", "--page")]
    no_skip = "--no-skip" in argv
    share = (1, 1)
    if len(args) > 1 and args[-1].isdigit() and args[-2].isdigit():
        share, args = (int(args[-2]), int(args[-1])), args[:-2]
        if not 1 <= share[0] <= share[1]:
            sys.exit(__doc__)
    elif not args and not {"--slow", "--webkit"} & set(argv):
        sys.exit(__doc__)

    def mine(names, whole=True):
        """This part's of the names; `whole`: files, which may run in pieces."""
        units = [u for n in names for u in (pieces(n) if whole and " " not in n else [(seconds(n), n)])]
        return dealt(units, *share)
    if "--on-mac" in argv:
        if len(args) != 1:
            sys.exit(__doc__)
        units = on_mac(os.path.abspath(args[0]), *share, page="--page" in argv,
                       only=changed(changed_files()) if "--changed" in argv else None)
        if "--list" in argv:
            print("\n".join(" ".join([n, *(f"[{k}]" for k, v in how.items() if v)]) for n, how in units))
            return 0
        if not os.path.isfile(args[0]):
            sys.exit(f"no engine: {args[0]}")
        return 1 if run_each(units) else 0
    if "--webkit" in argv:
        engine = os.path.abspath(args.pop(0)) if "--engine" in argv and args else None
        mods = args or [m for m in (changed(changed_files()) if "--changed" in argv else modules())
                        if in_webkit(m) and (of_2_0(m) or asks_server(m) or of_the_site(m) if engine else not of_2_0(m))]
        mods = mine(mods)
        if "--list" in argv:
            print("\n".join(mods))
            return 0
        if "--engine" in argv and not os.path.isfile(engine or ""):
            sys.exit(f"no engine: {engine}")
        print(f"in WebKit: {len(mods)} files, or pieces of them", flush=True)
        return 1 if run(mods, engine=engine, webkit=True) else 0
    if "--engine" in argv:
        if not args:
            sys.exit(__doc__)
        slow, mac = "--slow" in argv, "--mac" in argv
        engine, mods = os.path.abspath(args[0]), args[1:] or [
            m for m in modules() if of_2_0(m) or asks_server(m) and not slow and not mac]
        if mac:
            mods = [x for x in map(without_page, mods) if x]
        if slow:
            mods = tests_of([m for m in mods if drives_page(m)])
        mods = mine(mods, not slow)
        if "--list" in argv:
            print("\n".join(mods))
            return 0
        if not os.path.isfile(engine):
            sys.exit(f"no engine: {engine}")
        return 1 if run(mods, engine=engine, slow=SLOW_MS if slow else 0) else 0
    if "--slow" in argv:
        files = changed_files() if "--changed" in argv else set()
        mods = changed(files) if "--changed" in argv else args or modules()
        late = mine(tests_of([m for m in mods if m != ALONE and drives_page(m)]), False)
        whole = mine(reached(files))
        if "--list" in argv:
            print("\n".join(late + whole))
            return 0
        print(f"answers up to {SLOW_MS} ms late: {len(late)} tests", flush=True)
        failed = run(late, slow=SLOW_MS)
        if whole:
            print(f"at normal speed: {len(whole)} files, or pieces of them", flush=True)
            failed += run(whole)
        return 1 if failed else 0
    if no_skip:
        if not args:
            sys.exit(__doc__)
        names = mine(tests_of(args), False)
    else:
        if args or share == (1, 1) and argv[:2] != ["1", "1"]:
            sys.exit(__doc__)
        names = part(*share, "--mac" in argv)
    if "--list" in argv:
        print("\n".join(names))
        return 0
    if not names:
        sys.exit("no tests to run")
    return 1 if run(names, no_skip) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
