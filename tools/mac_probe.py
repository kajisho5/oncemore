"""A try on GitHub's Mac, set up exactly as CI's own Mac job is (DECISIONS §539).

    python tools/mac_probe.py 'python -W ignore press.py 25' [-n 2] > .github/workflows/probe.yml

writes a workflow whose steps are those of the job `macos` in ci.yml, up to
the one that runs the tests, and then the command. It runs on a push to the
branch claude/golden-mac; it is never merged.
"""

import argparse
import os
import re
import sys

CI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".github", "workflows", "ci.yml")
TESTS = "tools/test_part.py --on-mac"


def setup(text):
    """The steps of CI's job `macos` before its tests, as they stand there."""
    job = re.search(r"^  macos:\n(.*?)(?=^  [\w-]+:\n|\Z)", text, re.M | re.S).group(1)
    steps = re.split(r"(?m)^(?=      - )", job.split("    steps:\n", 1)[1])
    at = next(i for i, s in enumerate(steps) if TESTS in s)
    return "".join(steps[:at])


def workflow(text, command, times=1):
    lines = "\n".join("          " + x for x in command.splitlines())
    return (f"name: A try on a Mac (not for main)\n"
            f"on: {{push: {{branches: [claude/golden-mac]}}}}\n"
            f"permissions: {{contents: read}}\n"
            f"jobs:\n  mac:\n    runs-on: macos-latest\n    timeout-minutes: 60\n"
            f"    strategy: {{fail-fast: false, matrix: {{n: {list(range(1, times + 1))}}}}}\n"
            f"    env:\n      CARGO_PROFILE_RELEASE_CODEGEN_UNITS: \"16\"\n"
            f"      ONCEMORE_RUST_BIN: ${{{{ github.workspace }}}}/rust/target/release/oncemore-core\n"
            f"    steps:\n{setup(text)}      - name: The try\n        run: |\n{lines}\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command")
    ap.add_argument("-n", type=int, default=1, help="how many Macs try it")
    a = ap.parse_args()
    with open(CI, encoding="utf-8") as f:
        sys.stdout.write(workflow(f.read(), a.command, a.n))


if __name__ == "__main__":
    main()
