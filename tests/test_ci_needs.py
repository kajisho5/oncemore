"""CI installs what its no-skip steps need, and says so early (DECISIONS §424)."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ci_needs  # noqa: E402

CI = os.path.join(ROOT, ".github", "workflows", "ci.yml")


def ci_text():
    with open(CI, encoding="utf-8") as fh:
        return fh.read()


class CiNeeds(unittest.TestCase):
    def test_every_no_skip_job_installs_what_its_tests_need(self):
        self.assertEqual(ci_needs.problems(ci_text()), [])

    def test_there_are_no_skip_steps_to_check(self):
        # the check above passes trivially if it finds no step to check
        jobs = ci_needs.ci_jobs(ci_text())
        steps = {j: len(ci_needs.NO_SKIP.findall(b)) for j, b in jobs.items()}
        self.assertGreaterEqual(steps.get("ubuntu-rust", 0), 1, steps)
        self.assertGreaterEqual(steps.get("macos-rust", 0), 1, steps)

    def test_a_missing_install_is_found(self):
        # the macOS job before §424: no Playwright, so the Rust GUI test skipped
        text = ci_text()
        start = text.index("\n  macos-rust:\n")
        end = text.index("\n  macos-app:\n")
        mac = text[start:end]
        without = "\n".join(l for l in mac.splitlines() if "playwright" not in l.lower())
        found = ci_needs.problems(text[:start] + without + text[end:])
        self.assertTrue(any(f.startswith("macos-rust:") and "playwright" in f for f in found), found)
        self.assertFalse(any(f.startswith("ubuntu") for f in found), found)

    def test_a_missing_early_check_is_found(self):
        text = ci_text().replace("python tools/ci_needs.py tests.test_rust_parity", "true", 1)
        found = ci_needs.problems(text)
        self.assertTrue(any("before the no-skip step" in f for f in found), found)

    def test_an_unknown_tool_is_found(self):
        found = ci_needs.problems(ci_text(), reasons_of=lambda mods: ["needs frobnicate"])
        self.assertTrue(any("names no tool" in f for f in found), found)

    def test_the_full_suites_have_room(self):
        # step 7 (#289): macOS was cut with the suite unfinished (§426)
        import re
        jobs = ci_needs.ci_jobs(ci_text())
        for job in ("ubuntu", "ubuntu-2", "ubuntu-rust", "macos", "macos-2", "macos-rust"):
            m = re.search(r"timeout-minutes: (\d+)", jobs[job])
            self.assertGreaterEqual(int(m.group(1)), 90, job)

    def test_every_test_runs_once_in_the_parts(self):
        # §445: the parts together are every test file, each once
        import re
        import test_part
        jobs = ci_needs.ci_jobs(ci_text())
        for system in ("ubuntu", "macos"):
            ran = []
            for name, body in jobs.items():
                if name.split("-")[0] == system:
                    for n, of in re.findall(r"run: python tools/test_part\.py (\d+) (\d+)", body):
                        ran += test_part.part(int(n), int(of))
                    if ci_needs.NO_SKIP.search(body):
                        ran.append(test_part.ALONE)
            self.assertEqual(sorted(ran), test_part.modules(), system)

    def test_reasons_include_the_imported_gui_tests(self):
        reasons = ci_needs.skip_reasons(["tests.test_rust_parity"])
        self.assertIn("playwright not installed", reasons)
        self.assertIn("cargo is not installed", reasons)

    def test_would_skip_lists_a_skipped_test(self):
        class T(unittest.TestCase):
            @unittest.skipUnless(False, "needs frobnicate")
            def test_a(self):
                pass

            def test_b(self):
                pass

        T.__module__ = __name__
        globals()["_T"] = T
        try:
            found = ci_needs.would_skip([f"{__name__}._T"])
        finally:
            del globals()["_T"]
        self.assertEqual([w for _, w in found], ["needs frobnicate"])


if __name__ == "__main__":
    unittest.main()
