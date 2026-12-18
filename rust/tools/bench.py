"""Time the Python package and the Rust port on the parity cases.

    python rust/tools/bench.py

For each ported module: the cases of tests/rust_parity_cases.py run by
tests/rust_parity_cli.py (Python) and by the Rust driver (built first with
`cargo build --release`), each as its own process, best of 3; and the same
with no cases, which is what starting each costs (Python's start includes
importing oncemore)."""

import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from tests import rust_parity_cases  # noqa: E402

BIN = os.path.join(ROOT, "rust", "target", "release", "oncemore-core")


def best(cmd, runs=3):
    out = []
    for _ in range(runs):
        t = time.perf_counter()
        subprocess.run(cmd, check=True, capture_output=True, cwd=ROOT)
        out.append(time.perf_counter() - t)
    return min(out)


def main():
    subprocess.run(["cargo", "build", "--release", "--quiet", "--manifest-path",
                    os.path.join(ROOT, "rust", "Cargo.toml")], check=True)
    py = [sys.executable, os.path.join(ROOT, "tests", "rust_parity_cli.py")]
    with tempfile.TemporaryDirectory() as tmp:
        empty = os.path.join(tmp, "empty.json")
        with open(empty, "w") as f:
            json.dump([], f)
        py0, rs0 = best(py + [empty]), best([BIN, "parity", empty])
        print(f"{'module':<12}{'cases':>7}{'Python s':>11}{'Rust s':>9}{'ratio':>8}")
        print(f"{'(start)':<12}{0:>7}{py0:>11.3f}{rs0:>9.3f}")
        total = [0, 0.0, 0.0]
        for module in rust_parity_cases.MODULES:
            cases = rust_parity_cases.cases(module)
            path = os.path.join(tmp, module + ".json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(cases, f)
            p, r = best(py + [path]), best([BIN, "parity", path])
            total[0] += len(cases)
            total[1] += p - py0
            total[2] += r - rs0
            print(f"{module:<12}{len(cases):>7}{p:>11.3f}{r:>9.3f}{p / r:>8.1f}")
        print(f"{'all (less start)':<16}{total[0]:>3}{total[1]:>11.3f}{total[2]:>9.3f}"
              f"{total[1] / max(total[2], 1e-9):>8.1f}")


if __name__ == "__main__":
    main()
