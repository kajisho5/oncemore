"""CI installs what its no-skip steps need, and says so early (DECISIONS §424)."""

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ci_needs  # noqa: E402
import test_part  # noqa: E402

CI = os.path.join(ROOT, ".github", "workflows", "ci.yml")


def ci_text():
    with open(CI, encoding="utf-8") as fh:
        return fh.read()


class SlowMachine(unittest.TestCase):
    """The page's tests with late answers (DECISIONS §460)."""

    def test_answers_come_late_only_when_asked(self):
        from tests.test_gui import slow_answers

        class Handler:
            path = "/api/state"

            def do_GET(self):
                return "answer"
            do_POST = do_PUT = do_GET
        for ms, path, sleeps in (("", "/api/state", 0), ("700", "/api/state", 1), ("700", "/app.js", 0)):
            bound = type("Bound", (Handler,), {"path": path})
            with mock.patch.dict(os.environ, {"ONCEMORE_TEST_SLOW": ms}), mock.patch("time.sleep") as sleep:
                slow_answers(mock.Mock(RequestHandlerClass=bound))
                self.assertEqual(bound().do_GET(), "answer")
            self.assertEqual(sleep.call_count, sleeps, (ms, path))

    def test_ci_runs_the_changed_ones_and_all_at_night(self):
        job = ci_needs.ci_jobs(ci_text())["ubuntu-slow"]
        self.assertIn("test_part.py --slow", job)
        self.assertIn("!= 'schedule' && '--changed'", job)
        self.assertIn("fetch-depth: 0", job)

    def test_a_failure_with_late_answers_fails(self):
        said = []

        def run(names, no_skip=False, workers=None, slow=0):
            said.append((names, slow))
            return ["x"] if slow else []
        with mock.patch.object(test_part, "run", run), mock.patch.object(test_part, "changed_files", lambda: {"tests/test_assistant.py"}), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(test_part.main(["--slow", "--changed"]), 1)
        self.assertEqual([s for _, s in said], [test_part.SLOW_MS, 0])
        self.assertTrue(said[0][0])

    def test_a_change_to_the_page_runs_every_test_that_drives_it(self):
        page = [m for m in test_part.modules() if m != test_part.ALONE and test_part.drives_page(m)]
        with mock.patch.dict(os.environ):
            os.environ.pop("CI", None)
            found = test_part.reached({"oncemore/gui/static/app.js"})
            self.assertEqual([m for m in page if m not in found], [])
            # (and what reads a changed file by its name: a help page's
            # questions were first checked in CI for 1.6.30; §477)
            self.assertIn("tests.test_faq", test_part.reached({"oncemore/gui/static/manual-ja.md"}))
            self.assertEqual(len(found), len(set(found)))
            self.assertEqual(test_part.reached({"oncemore/menu.py", "tests/test_faq.py"}), ["tests.test_faq"])
            os.environ["CI"] = "true"     # (its other jobs run them)
            self.assertEqual(test_part.reached({"oncemore/gui/static/app.js"}), [])


class ATemporaryFolderAsAMacs(unittest.TestCase):
    """1.6.30 failed on a Mac alone in a test's own words: it compared a path
    with the place the app gives for it (DECISIONS §479)."""

    def test_every_test_gets_a_link(self):
        seen = []

        def child(cmd, env=None, **_):
            at = env["TMPDIR"]
            seen.append((os.path.isdir(at), os.path.realpath(at) == at, env.get("ONCEMORE_TEST_SLOW")))
            seen.append(at)
            return mock.Mock(returncode=0, stdout=b"Ran 1 test in 0.1s\n\nOK\n")
        with mock.patch.dict(os.environ), mock.patch("subprocess.run", child), \
                contextlib.redirect_stdout(io.StringIO()):
            os.environ.pop("ONCEMORE_TEST_SLOW", None)
            self.assertEqual(test_part.run(["a"], workers=1), [])
            self.assertEqual(test_part.run(["a"], workers=1, slow=700), [])
        self.assertEqual([seen[0], seen[2]], [(True, False, None), (True, False, "700")])
        self.assertFalse(os.path.exists(seen[1]) or os.path.exists(seen[3]))      # (and is taken away)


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

    def test_the_rust_cores_own_tests_run(self):
        # (they were written and never run in CI until §440)
        jobs = ci_needs.ci_jobs(ci_text())
        for job in ("ubuntu-rust", "macos-rust"):
            self.assertIn("cargo test --release --lib --manifest-path rust/Cargo.toml", jobs[job], job)
        self.assertIn("test_part.py --engine rust/target/release/oncemore-core", jobs["ubuntu-app-rust"])

    def test_an_install_that_hangs_is_tried_again(self):
        # (apt-get stood still for 30 min in one job while every other had passed; §470)
        for job, text in ci_needs.ci_jobs(ci_text()).items():
            for line in text.splitlines():
                if "apt-get" in line and not line.strip().startswith("#"):
                    self.assertTrue(line.strip().startswith("again apt-get"), f"{job}: {line}")
            self.assertEqual("again apt-get" in text, "sudo timeout -k 10 300" in text, job)

    def test_the_full_suites_have_room(self):
        # step 7 (#289): macOS was cut with the suite unfinished (§426)
        jobs = ci_needs.ci_jobs(ci_text())
        for job in ("ubuntu", "ubuntu-2", "ubuntu-rust", "ubuntu-app-rust", "macos", "macos-app", "macos-rust"):
            m = re.search(r"timeout-minutes: (\d+)", jobs[job])
            self.assertGreaterEqual(int(m.group(1)), 90, job)

    def test_every_test_runs_once_in_the_parts(self):
        # §445: the parts together are every test file, each once; on a Mac all
        # but the classes that drive the page in a browser, which are there at
        # night (§457, §490)
        jobs = ci_needs.ci_jobs(ci_text())
        for system in ("ubuntu", "macos"):
            ran = []
            for name, body in jobs.items():
                if name.split("-")[0] == system:
                    for n, of, rest in re.findall(r"run: python tools/test_part\.py (\d+) (\d+)(.*)", body):
                        ran += test_part.part(int(n), int(of), "--mac" in rest)
                        if "--mac" in rest:
                            self.assertEqual(system, "macos")
                            self.assertIn("github.event_name != 'schedule' && '--mac'", rest)
                    if ci_needs.NO_SKIP.search(body):
                        ran.append(test_part.ALONE)
            want = [test_part.without_page(m) if system == "macos" and test_part.browser_only(m) else m
                    for m in test_part.modules()]
            self.assertEqual(sorted(ran), sorted(x for x in want if x), system)
        self.assertIn("schedule:", ci_text())
        self.assertFalse(test_part.browser_only("tests.test_e2e"))
        self.assertFalse(test_part.browser_only("tests.test_burn"))

    def test_a_mac_runs_what_needs_no_page(self):
        # §490: the black after a title was empty with a Mac's ffmpeg, and its
        # tests were left out there for the one test of the page beside them
        ran = " ".join(test_part.part(1, 1, True)).split()
        self.assertIn("tests.test_title_end_488.TestTheDisc", ran)
        self.assertNotIn("tests.test_title_end_488.TestTheSetting", ran)
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "t_mixed.py"), "w") as fh:
                fh.write("import unittest\nfrom playwright.sync_api import sync_playwright\n"
                         "needs = unittest.skipUnless(sync_playwright, 'x')\n"
                         "def shown():\n    return sync_playwright()\n"
                         "def drawn():\n    return shown()\n"
                         "class Plain(unittest.TestCase):\n    def test_a(self):\n        pass\n"
                         "class Helped(unittest.TestCase):\n    def test_a(self):\n        drawn()\n"
                         "class Based(Helped):\n    def test_b(self):\n        pass\n"
                         "@needs\nclass Marked(unittest.TestCase):\n    def test_a(self):\n        pass\n"
                         "class Other(unittest.TestCase):\n    def test_a(self):\n        self.fail('no')\n")
            with mock.patch.object(test_part, "ROOT", d), contextlib.redirect_stdout(io.StringIO()) as said:
                names = test_part.without_page("t_mixed")
                self.assertEqual(names, "t_mixed.Plain t_mixed.Other")
                self.assertEqual(test_part.run([names]), [names])       # (run together, and one that fails is seen)
            self.assertIn("Ran 2 tests", said.getvalue())

    def test_what_2_0_added_runs_with_the_engine(self):
        """tests/test_2_*.py need the Rust engine: a job of Linux and one of the Mac run them, and a skip fails there
        (§491)."""
        jobs = ci_needs.ci_jobs(ci_text())
        run = "python tools/test_part.py --engine rust/target/release/oncemore-core"
        self.assertIn(run + "\n", jobs["ubuntu-app-rust"])
        self.assertIn(run + " --slow", jobs["ubuntu-app-rust"])
        self.assertIn(run + " --mac", jobs["macos-rust"])
        new = [m for m in test_part.modules() if test_part.of_2_0(m)]
        self.assertTrue(new)
        with tempfile.NamedTemporaryFile() as engine:
            def listed(*more):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(test_part.main(["--engine", engine.name, *more, "--list"]), 0)
                return out.getvalue().split()
            self.assertLessEqual(set(new) | {"tests.test_gui"}, set(listed()))
            # late answers: the files with a page alone; on a Mac: the classes without one alone
            self.assertIn("tests.test_2_engine.Page.test_a_page", listed("--slow"))
            self.assertIn("tests.test_2_engine.Engine", listed("--mac"))
            for how in ("--slow", "--mac"):
                self.assertTrue(all(x.startswith("tests.test_2_") for x in listed(how)), how)
            self.assertFalse([x for x in listed("--mac") if ".Page" in x])
        for name, engine, fails in (("tests.test_2_x", "e", True), ("tests.test_gui", "e", False), ("tests.test_2_x", None, False)):
            env = {**({"ONCEMORE_TEST_ENGINE": engine} if engine else {})}
            done = mock.Mock(returncode=0, stdout=b"test_a ... skipped 'no'\nRan 1 test in 0s\nOK (skipped=1)")
            with mock.patch.object(test_part.subprocess, "run", return_value=done), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(bool(test_part._run([name], False, 1, env)), fails, (name, engine))

    def test_the_page_is_tried_in_webkit_on_the_rust_engine(self):
        """The Mac app shows its page in WebKit and runs on the Rust engine: both together, on a Mac (§506)."""
        job = ci_needs.ci_jobs(ci_text())["macos-app-rust"]
        self.assertIn("playwright install webkit", job)
        self.assertIn("test_part.py --webkit --engine ", job)
        self.assertIn("== 'pull_request' && '--changed'", job)      # (all of them at night, and when asked)
        self.assertIn("fetch-depth: 0", job)
        with tempfile.NamedTemporaryFile() as engine:
            def listed(*how):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(test_part.main([*how, "--list"]), 0)
                return set(out.getvalue().split())
            webkit = listed("--webkit", "--engine", engine.name)
            rust = listed("--engine", engine.name)
        # a file that drives the app's page and is in neither list is a page test that the app as it is
        # released never sees: these have no server of the app (the player of the web sample, two readers of texts)
        none = {"tests.test_angles_app", "tests.test_ci_needs", "tests.test_pagekeys", "tests.test_web", "tests.test_web_still"}
        page = {m for m in test_part.modules() if test_part.drives_page(m) and m != test_part.ALONE} - none
        self.assertEqual(page - rust, set())
        own = {m for m in page if "chromium.launch" in test_part.source(m)} - {"tests.test_gui"}
        self.assertEqual(page - webkit, own)
        self.assertLessEqual({"tests.test_easy_451", "tests.test_press_menus_485", "tests.test_2_engine"}, webkit)
        with mock.patch.object(test_part.subprocess, "run", return_value=mock.Mock(returncode=0, stdout=b"Ran 1 test in 0s")) as ran, \
                contextlib.redirect_stdout(io.StringIO()):
            test_part.run(["tests.test_x"], webkit=True)
        self.assertEqual(ran.call_args.kwargs["env"]["ONCEMORE_TEST_BROWSER"], "webkit")

    def test_every_engine_is_where_its_job_builds_it(self):
        """What a step's `--engine` names was built by a step before it in the same job. The Mac app's engine is
        built for a named processor, in a folder of that name: the first run in WebKit looked beside it (§506)."""
        with open(os.path.join(ROOT, "macos", "build_app.sh"), encoding="utf-8") as fh:
            app = fh.read()
        self.assertIn('RUST_TARGET="$PBS_ARCH-apple-darwin"', app)
        self.assertIn('cp "$CARGO_TARGET_DIR/$RUST_TARGET/release/oncemore-core" ', app)
        named = []
        for name, job in ci_needs.ci_jobs(ci_text()).items():
            for m in re.finditer(r"--engine (\S+)", job):
                before, built = job[:m.start()], set()
                if "cargo build --release --manifest-path rust/Cargo.toml" in before or "--no-skip tests.test_rust_parity" in before:
                    built.add("rust/target/release/oncemore-core")
                if "macos/build_app.sh" in before and "ONCEMORE_ENGINE: rust" in before:
                    built.add("rust/target/aarch64-apple-darwin/release/oncemore-core")
                self.assertIn(m.group(1), built, name)
                named.append(name)
        self.assertEqual(set(named), {"ubuntu-app-rust", "macos-rust", "macos-app-rust"})

    def test_the_mac_jobs_fit_at_the_same_time(self):
        # GitHub runs five Mac jobs at a time on this plan (§457)
        with open(os.path.join(ROOT, ".github", "workflows", "release.yml"), encoding="utf-8") as fh:
            rel = fh.read()
        on_pr = json.loads(re.search(r"'pull_request' && '(\[.*?\])'", rel).group(1))
        macs = [j for j, b in ci_needs.ci_jobs(ci_text()).items() if "runs-on: macos" in b]
        self.assertLessEqual(len(macs) + len(on_pr), 5, macs)

    def test_a_failure_and_a_skip_fail_the_run(self):
        with tempfile.TemporaryDirectory() as d:
            for name, body in (("good", "pass"), ("bad", "self.fail('no')"), ("skip", "self.skipTest('no tool')")):
                with open(os.path.join(d, f"t_{name}.py"), "w") as fh:
                    fh.write("import unittest\nclass T(unittest.TestCase):\n"
                             f"    def test_a(self):\n        {body}\n")
            with mock.patch.object(test_part, "ROOT", d), contextlib.redirect_stdout(io.StringIO()):
                names = ["t_good", "t_bad", "t_skip", "t_absent"]
                self.assertEqual(sorted(test_part.run(names)), ["t_absent", "t_bad"])
                self.assertEqual(sorted(test_part.run(names, no_skip=True)), ["t_absent", "t_bad", "t_skip"])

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
