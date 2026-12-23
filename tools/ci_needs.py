"""What a no-skip CI step needs, checked before it runs (DECISIONS §424).

Some CI steps fail if any test is skipped (the Rust port's parity suite,
§396). A test that skips without a tool then fails the job only after the
whole suite has run, and only on the runner that lacks the tool. This file
catches that earlier, twice:

* ``tests/test_ci_needs.py`` reads ``.github/workflows/ci.yml`` and, for
  every job with a no-skip step, checks that the job installs what each
  skip reason in those tests names (the table ``NEEDS``). It runs with the
  ordinary tests, so a missing install shows before anything is pushed.
* ``python tools/ci_needs.py MODULE...`` runs first in each such job: it
  only loads the tests and lists the ones that would be skipped on this
  runner, so a missing tool fails the job in seconds, not after the suite.
"""

import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# A skip reason (lower case, searched) -> text the CI job must contain to
# install that tool. A reason that matches none of these is an error: add
# the tool here and its install step to every job that needs it.
NEEDS = (
    (r"\bcargo\b|\brust\b", "rustup toolchain install"),
    (r"\bplaywright\b", "playwright install"),
    (r"\bffprobe\b|\bffmpeg\b", "ffmpeg"),
    (r"\blibbluray\b", "libbluray"),
    (r"\blibdvdnav\b", "dvdnav"),
    (r"\bxorriso\b", "xorriso"),
)

SKIP_RE = re.compile(
    r"""(?:unittest\.skip(?:Unless|If)\(.*?,\s*|skipTest\(\s*)(?P<q>["'])(?P<why>.+?)(?P=q)""")


def load(modules):
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return unittest.defaultTestLoader.loadTestsFromNames(list(modules))


def tests_in(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from tests_in(item)
        else:
            yield item


def source_modules(modules):
    """The modules whose tests a run of ``modules`` loads (imports included)."""
    seen = []
    for test in tests_in(load(modules)):
        name = type(test).__module__
        if name not in seen:
            seen.append(name)
    return seen


def skip_reasons(modules):
    """Every skip reason written in the tests that ``modules`` load."""
    out = []
    for name in source_modules(modules):
        path = sys.modules[name].__file__
        with open(path, encoding="utf-8") as fh:
            for m in SKIP_RE.finditer(fh.read()):
                if m.group("why") not in out:
                    out.append(m.group("why"))
    return out


def need_for(reason):
    for pattern, text in NEEDS:
        if re.search(pattern, reason.lower()):
            return text
    return None


def ci_jobs(text):
    """{job name: its lines} from a workflow file (top-level jobs only)."""
    jobs, name = {}, None
    inside = False
    for line in text.splitlines():
        if line.startswith("jobs:"):
            inside = True
            continue
        if not inside:
            continue
        m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if m:
            name = m.group(1)
            jobs[name] = []
        elif name:
            jobs[name].append(line)
    return {k: "\n".join(v) for k, v in jobs.items()}


NO_SKIP = re.compile(r"python tools/test_part\.py --no-skip ((?:tests\.\S+ ?)+)")
# (all that runs on a Mac: the Rust port's comparison is in it, with no skip; §530)
ON_MAC = re.compile(r"python tools/test_part\.py --on-mac ")


def parts(job):
    """The text of a job once for each part its matrix has."""
    m = re.search(r"^        part: \[([\d, ]+)\]$", job, re.M)
    return [job.replace("${{ matrix.part }}", n.strip()) for n in m.group(1).split(",")] if m else [job]


def problems(ci_text, reasons_of=skip_reasons):
    """What each no-skip step's job lacks; an empty list when nothing."""
    found = []
    for job, body in ci_jobs(ci_text).items():
        for m in [*NO_SKIP.finditer(body), *ON_MAC.finditer(body)]:
            mods = m.group(1).split() if m.re is NO_SKIP else ["tests.test_rust_parity"]
            pre = "python tools/ci_needs.py " + " ".join(mods)
            at = body.find(pre)
            if at < 0 or at > m.start():
                found.append(f"{job}: run `{pre}` before the no-skip step")
            for why in reasons_of(mods):
                need = need_for(why)
                if need is None:
                    found.append(f"{job}: skip reason {why!r} names no tool in tools/ci_needs.py NEEDS")
                elif need not in body:
                    found.append(f"{job}: {' '.join(mods)} skips without it ({why!r}) "
                                 f"but the job does not install it ({need!r} not found)")
    return found


def would_skip(modules):
    """(test id, reason) for each test that this runner would skip."""
    out = []
    for test in tests_in(load(modules)):
        method = getattr(type(test), test._testMethodName, None)
        for owner in (type(test), method):
            if getattr(owner, "__unittest_skip__", False):
                out.append((test.id(), getattr(owner, "__unittest_skip_why__", "")))
                break
    return out


def main(argv):
    if not argv:
        print("usage: python tools/ci_needs.py MODULE...", file=sys.stderr)
        return 2
    skips = would_skip(argv)
    for test_id, why in skips:
        print(f"would be skipped: {test_id} ({why})")
    if skips:
        print(f"{len(skips)} test(s) would be skipped; install what they need first.", file=sys.stderr)
        return 1
    print("nothing would be skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
