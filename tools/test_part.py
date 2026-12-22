"""Run one part of the test suite (DECISIONS §445).

    python tools/test_part.py <part> <parts> [--list]

The parts are run at the same time by CI's jobs. Every tests/test_*.py is in
exactly one part, but for tests/test_rust_parity.py, which has jobs of its own
where nothing may be skipped. Without CI, run the whole suite with
`python -m unittest discover -s tests -t .`.
"""

import glob
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALONE = "tests.test_rust_parity"


def modules():
    return sorted("tests." + os.path.basename(p)[:-3]
                  for p in glob.glob(os.path.join(ROOT, "tests", "test_*.py")))


def part(n, of):
    """The modules of part `n` (1 to `of`): dealt out in turn by name."""
    return [m for m in modules() if m != ALONE][n - 1::of]


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--list"]
    if len(args) != 2 or not all(a.isdigit() for a in args) or not 1 <= int(args[0]) <= int(args[1]):
        sys.exit(__doc__)
    mods = part(int(args[0]), int(args[1]))
    if "--list" in sys.argv:
        print("\n".join(mods))
    else:
        sys.exit(subprocess.run([sys.executable, "-m", "unittest", "-v", *mods], cwd=ROOT).returncode)
