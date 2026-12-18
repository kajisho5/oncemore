"""The Rust port of oncemore's pure calculations (rust/) against the Python
package, byte for byte (DECISIONS §396).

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
starts, buttons' times, names on one line, a chapter menu's layout).

Without cargo the test is skipped; CI installs a Rust toolchain on Ubuntu
and macOS and fails if it is skipped there.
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
    def check(self, module):
        cases = rust_parity_cases.cases(module)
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

    def test_refusals_are_compared(self):
        # every module's cases include inputs the code refuses (the error's
        # words are compared too), and the schema's cases invalid projects
        for module in ("schemalite", "navscript", "project", "uops"):
            py, _ = run_both(rust_parity_cases.cases(module))
            lines = [json.loads(x) for x in py.stdout.splitlines()]
            refused = sum(1 for x in lines if "raise" in x or (module == "schemalite" and x["ok"]))
            self.assertGreater(refused, 10, module)

    def test_rust_unit_tests(self):
        out = subprocess.run([CARGO, "test", "--release", "--quiet", "--manifest-path",
                              os.path.join(ROOT, "rust", "Cargo.toml")], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()
