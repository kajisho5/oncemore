"""CI installs what its no-skip steps need, and says so early (DECISIONS §424)."""

import contextlib
import io
import json
import os
import re
import subprocess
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
                mock.patch.dict(os.environ), contextlib.redirect_stdout(io.StringIO()):
            os.environ.pop("CI", None)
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
            # (a change to what encodes: 2.2.0's was first noticed in CI; §569)
            self.assertEqual(test_part.reached({"rust/src/menu.rs", "rust/src/graph.rs"}), ["tests.test_same_encodes_531"])
            os.environ["CI"] = "true"     # (its other jobs run them)
            self.assertEqual(test_part.reached({"oncemore/gui/static/app.js", "tests/test_faq.py"}), [])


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


class LateAnswersAsInCi(unittest.TestCase):
    """A dialog's test failed in CI alone: here the shell named an engine, which answers at once, so nothing was late
    (DECISIONS §569)."""

    def test_an_engine_of_the_shell_is_not_asked(self):
        seen = []

        def child(cmd, env=None, **_):
            seen.append([env.get(k) for k in ("ONCEMORE_TEST_SLOW", "ONCEMORE_TEST_ENGINE", "ONCEMORE_RUST_BIN")])
            return mock.Mock(returncode=0, stdout=b"Ran 1 test in 0.1s\n\nOK\n")
        with mock.patch.dict(os.environ, {"ONCEMORE_TEST_ENGINE": "/e", "ONCEMORE_RUST_BIN": "/e"}), mock.patch("subprocess.run", child), \
                contextlib.redirect_stdout(io.StringIO()):
            os.environ.pop("ONCEMORE_TEST_SLOW", None)
            test_part.run(["a"], workers=1, slow=700)
            test_part.run(["a"], workers=1, slow=700, engine="/other")
            test_part.run(["a"], workers=1)
        self.assertEqual(seen, [["700", None, None], ["700", "/other", "/e"], [None, "/e", "/e"]])


class CiNeeds(unittest.TestCase):
    def test_every_no_skip_job_installs_what_its_tests_need(self):
        self.assertEqual(ci_needs.problems(ci_text()), [])

    def test_there_are_no_skip_steps_to_check(self):
        # the check above passes trivially if it finds no step to check
        jobs = ci_needs.ci_jobs(ci_text())
        self.assertRegex(jobs["ubuntu-rust"], ci_needs.NO_SKIP)
        for job in ("macos", "macos-app"):
            self.assertRegex(jobs[job], ci_needs.ON_MAC)

    def test_a_missing_install_is_found(self):
        # the macOS job before §424: no Playwright, so the Rust GUI test skipped
        text = ci_text()
        start = text.index("\n  macos:\n")
        end = text.index("\n  macos-app:\n")
        mac = text[start:end]
        without = "\n".join(l for l in mac.splitlines() if "playwright" not in l.lower())
        found = ci_needs.problems(text[:start] + without + text[end:])
        self.assertTrue(any(f.startswith("macos:") and "playwright" in f for f in found), found)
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
        for job in ("ubuntu-rust", "macos"):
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
        for job in ("ubuntu", "ubuntu-rust", "ubuntu-app-rust", "ubuntu-slow", "macos", "macos-app"):
            m = re.search(r"timeout-minutes: (\d+)", jobs[job])
            self.assertGreaterEqual(int(m.group(1)), 90, job)

    def runs(self, job):
        """What a job's steps run, for each of its parts: [the words after tools/test_part.py]."""
        return [run.split() for text in ci_needs.parts(ci_needs.ci_jobs(ci_text())[job])
                for run in re.findall(r"run: python tools/test_part\.py ([^\n$]*)$", text, re.M)]

    def listed(self, *words):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(test_part.main([*words, "--list"]), 0)
        return out.getvalue().splitlines()

    def test_every_test_runs_once_in_the_parts(self):
        """The parts of a job together are every test once (§445, §530): the whole suite, the Rust port's
        comparison, the app's tests on the Rust engine."""
        with tempfile.NamedTemporaryFile() as engine:
            for job, whole in (("ubuntu", ["1", "1"]), ("ubuntu-rust", ["--no-skip", test_part.ALONE]),
                               ("ubuntu-app-rust", ["--engine", engine.name])):
                runs = [r for r in self.runs(job) if "--slow" not in r]
                self.assertEqual([r[-2:] for r in runs], [[str(n + 1), str(len(runs))] for n in range(len(runs))], job)
                ran = [t for r in runs for name in self.listed(*(whole[:-2] if job == "ubuntu" else whole), *r[-2:])
                       for t in test_part.tests_of(name.split())]
                want = [t for m in ([m for m in test_part.modules() if m != test_part.ALONE] if job == "ubuntu" else self.listed(*whole))
                        for t in test_part.tests_of(m.split())]
                self.assertEqual(sorted(ran), sorted(want), job)
        self.assertGreater(len(self.runs("ubuntu")), 1)
        self.assertIn("schedule:", ci_text())
        self.assertFalse(test_part.browser_only("tests.test_e2e"))
        self.assertFalse(test_part.browser_only("tests.test_burn"))

    def test_a_mac_runs_all_of_its_own_once(self):
        """The five Mac jobs' parts together: what needs no page, the comparison with no skip, what 2.0 added on the
        engine, the page in WebKit on the engine (the changed files' in a pull request); at night those of the page
        in Chromium too, but for the site's, whose films it does not play (§457, §490, §506, §530, §562)."""
        self.assertTrue(any(test_part.of_the_site(m) and test_part.in_webkit(m) for m in test_part.modules()))
        jobs = ci_needs.ci_jobs(ci_text())
        five = {n: b.replace("${{ needs.what.outputs.macs }}", "5") for n, b in jobs.items()}
        asked = [re.sub(r"\s+", " ", m) for j in ("macos", "macos-app") for text in ci_needs.parts(five[j])
                 for m in re.findall(r"run: >-\n\s+python tools/test_part\.py (--on-mac [^\n]+\n[^\n]+ 5)$|"
                                     r"run: >-\n\s+python tools/test_part\.py (--on-mac [^\n]+\n[^\n]+\n[^\n]+ 5)$", text, re.M)
                 for m in m if m]
        self.assertEqual([a.split()[-2:] for a in asked], [[str(n + 1), "5"] for n in range(5)])
        for a in asked:
            self.assertRegex(a, r"^--on-mac \S+ \$CHANGED ")
            self.assertIn("github.event_name == 'schedule' && '--page'", a)
        plain = [test_part.without_page(m) if test_part.browser_only(m) else m for m in test_part.modules() if m != test_part.ALONE]
        page = [m for m in test_part.modules() if test_part.in_webkit(m) and (test_part.of_2_0(m) or test_part.asks_server(m) or test_part.of_the_site(m))]
        new = [x for m in test_part.modules() if test_part.of_2_0(m) for x in [test_part.without_page(m)] if x]

        def tests(names):
            return sorted(t for n in names if n for t in test_part.tests_of(n.split()))
        for how, first, last in (({}, plain, page), ({"files": ["oncemore/project.py", "tests/test_gui.py", "tests/test_burn.py"]}, plain, ["tests.test_gui"]),
                                 ({"page": True}, [m for m in test_part.modules() if m != test_part.ALONE and not test_part.of_the_site(m)], page)):
            ran = [u for n in range(5) for u in test_part.on_mac("/engine", n + 1, 5, **how)]
            self.assertEqual(tests(n for n, h in ran if not h), tests(first), how)
            self.assertEqual(sorted(n for n, h in ran if h == {"no_skip": True}), sorted(test_part.tests_of([test_part.ALONE])))
            self.assertEqual(tests(n for n, h in ran if h == {"engine": "/engine"}), tests(new))
            self.assertEqual(tests(n for n, h in ran if h == {"engine": "/engine", "webkit": True}), tests(last), how)
            self.assertEqual(len(ran), sum(h in ({}, {"no_skip": True}, {"engine": "/engine"}, {"engine": "/engine", "webkit": True})
                                           for _, h in ran))

    def test_the_parts_take_as_long_as_each_other(self):
        """One part of two took 23 minutes and the other 20, with one file of 17 among them (§530): a file that takes
        long is run in pieces, its classes that make something for all their tests whole."""
        took = {name: s for s, name in test_part.suite()}
        for of in (2, 5, 8):
            sums = [sum(took[n] for n in test_part.part(k + 1, of)) for k in range(of)]
            self.assertLess(max(sums) - min(sums), test_part.PIECE, of)
        self.assertLessEqual(max(took.values()), 2 * test_part.PIECE)
        gui, e2e = test_part.pieces("tests.test_gui"), test_part.pieces("tests.test_e2e")
        self.assertGreater(len(gui), 4)
        self.assertGreater(len(e2e), 2)
        once = {c for c, o in test_part.classes("tests.test_e2e").items() if o}
        self.assertTrue(once)
        for name in (x for _, names in e2e for x in names.split()):
            self.assertFalse(name.count(".") == 3 and name.split(".")[2] in once, name)      # (such a class is named whole)
        # what the job with the app gets is as much less as the app takes
        units = test_part.for_mac("/engine")
        took = {what: s for s, what in units}
        load = [sum(took[what] for what in test_part.dealt(units, k + 1, 5, test_part.APP)) for k in range(5)]
        self.assertLess(max(load[:4]) - min(load[:4]), test_part.PIECE)
        self.assertAlmostEqual(min(load[:4]) - load[4], test_part.APP, delta=test_part.PIECE)

    def test_a_mac_runs_what_the_change_is_about(self):
        """A pull request that touched a page of the manual held five Macs for half an hour, most of it for the Python
        package, which nobody gets any more (§565)."""
        def ran(*files):
            return {(name, *how) for _, (name, how) in test_part.for_mac("/engine", files=set(files))}
        everything = {(name, *how) for _, (name, how) in test_part.for_mac("/engine")}
        engine, skipless = ("engine", "/engine"), ("no_skip", True)
        self.assertEqual(ran("README.md", "docs/DECISIONS.md", "site/index.html", "oncemore/gui/static/app.js"), set())
        # a test file: it, without the page, and the page in WebKit
        one = ran("tests/test_burn.py")
        self.assertEqual(one, {x for x in everything if x[0].split(".")[1] == "test_burn"})
        self.assertTrue(one)
        self.assertTrue(any(("webkit", True) in x for x in ran("tests/test_easy_451.py")))
        # what test files share: those that use it
        self.assertEqual({x[0].split(".")[1] for x in ran("tests/press_all.py")},
                         {m[6:] for m in test_part.modules() if re.search(r"\bpress_all\b", test_part.source(m))
                          and (test_part.in_webkit(m) and test_part.asks_server(m) or test_part.suite(True, (m,)))})
        # the app's own scripts: the tests that name them
        self.assertIn(("tests.test_promises",), ran("macos/build_app.sh"))
        self.assertIn(("tests.test_2_mac_app.Scripts", engine), ran("macos/smoke_test.sh"))
        # the engine: the comparison and what 2.0 added, whole, and nothing of the Python package's
        for file in ("rust/src/build.rs", "contract/contract.json", "oncemore/project.schema.json", "tests/rust_parity_cli.py"):
            self.assertEqual({x for x in ran(file) if len(x) > 1 or "parity" not in file},
                             {x for x in everything if skipless in x or engine in x and ("webkit", True) not in x}, file)
        # the Python package, and what all tests use: all of it
        for file in ("oncemore/project.py", "tests/__init__.py", "macos/ci_tools.sh"):
            self.assertLessEqual({x for x in everything if len(x) == 1}, ran(file), file)
        self.assertLess(ran("tests/__init__.py"), ran("oncemore/project.py"))

    def test_the_macs_that_a_change_needs(self):
        """Five, or the app's alone; the jobs that ask it, and what they do with the answer (§565)."""
        self.assertEqual([test_part.macs(f) for f in (None, {"rust/src/build.rs"}, {"oncemore/project.py"}, {"README.md"},
                                                      {"tests/test_burn.py", "macos/build_app.sh"}, set())], [5, 5, 5, 1, 1, 1])
        text = ci_text()
        jobs = ci_needs.ci_jobs(text)
        self.assertIn('macs="$(python3 tools/test_part.py --macs $CHANGED)"', jobs["what"])
        self.assertIn("fetch-depth: 0", jobs["what"])
        self.assertIn("macs: ${{ steps.macs.outputs.macs }}", jobs["what"])
        for job in ("macos", "macos-app"):
            self.assertIn("needs: what\n", jobs[job].split("steps:")[0])
        self.assertIn("if: needs.what.outputs.macs == '5'\n", jobs["macos"].split("steps:")[0])
        self.assertNotIn("if:", jobs["macos-app"].split("steps:")[0])
        self.assertRegex(jobs["macos-app"], r"\$\{\{ needs\.what\.outputs\.macs \}\} \$\{\{ needs\.what\.outputs\.macs \}\}\s*$")
        # less only for a pull request and a push; the push is compared with what main was before it
        self.assertIn("CHANGED: ${{ (github.event_name == 'pull_request' || github.event_name == 'push') && '--changed' || '' }}", text)
        self.assertIn("ONCEMORE_SINCE: ${{ github.event_name == 'push' && github.event.before || 'origin/main' }}", text)
        with tempfile.TemporaryDirectory() as d:
            def git(*args):
                return subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a", *args], cwd=d, check=True, stdout=subprocess.PIPE, text=True).stdout.strip()
            git("init", "-q", "-b", "main")
            at = []
            for name in ("one", "two", "three"):
                with open(os.path.join(d, name), "w") as fh:
                    fh.write(name)
                git("add", name)
                git("commit", "-q", "-m", name)
                at.append(git("rev-parse", "HEAD"))
            git("update-ref", "refs/remotes/origin/main", at[1])
            with mock.patch.object(test_part, "ROOT", d):
                for since, changed in (("", {"three"}), (at[0], {"two", "three"}), ("origin/main", {"three"})):
                    with mock.patch.dict(os.environ, ONCEMORE_SINCE=since):
                        self.assertEqual(test_part.changed_files(), changed, since)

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
        self.assertRegex(jobs["ubuntu-app-rust"], re.escape(run) + r" \$\{\{ matrix\.part \}\} \d")
        self.assertRegex(jobs["ubuntu-app-rust"], re.escape(run) + r" --slow \$\{\{ matrix\.part \}\} \d")
        new = [m for m in test_part.modules() if test_part.of_2_0(m)]
        self.assertTrue(new)
        with tempfile.NamedTemporaryFile() as engine:
            def listed(*more):
                return " ".join(self.listed("--engine", engine.name, *more)).split()
            self.assertLessEqual(set(new) - set(listed()), {m for m in new if test_part.seconds(m) > test_part.PIECE})
            self.assertIn("tests.test_gui.", " ".join(listed()))
            # late answers: the files with a page alone; on a Mac: the classes without one alone
            self.assertIn("tests.test_2_engine.Page.test_a_page", listed("--slow"))
            self.assertIn("tests.test_2_engine.Engine", listed("--mac"))
            for how in ("--slow", "--mac"):
                self.assertTrue(all(x.startswith("tests.test_2_") for x in listed(how)), how)
            self.assertFalse([x for x in listed("--mac") if ".Page" in x])
        for name, engine, fails in (("tests.test_2_x", "e", True), ("tests.test_gui", "e", False), ("tests.test_2_x", None, False)):
            done = mock.Mock(returncode=0, stdout=b"test_a ... skipped 'no'\nRan 1 test in 0s\nOK (skipped=1)")
            with mock.patch.object(test_part.subprocess, "run", return_value=done), mock.patch.dict(os.environ), \
                    contextlib.redirect_stdout(io.StringIO()):
                os.environ.pop("ONCEMORE_TEST_ENGINE", None)
                self.assertEqual(bool(test_part.run([name], workers=1, engine=engine)), fails, (name, engine))

    def test_the_page_is_tried_in_webkit_on_the_rust_engine(self):
        """The Mac app shows its page in WebKit and runs on the Rust engine: both together, on a Mac (§506)."""
        for name in ("macos", "macos-app"):
            job = ci_needs.ci_jobs(ci_text())[name]
            self.assertIn("playwright install chromium webkit", job)
            self.assertIn("test_part.py --on-mac ", job)
            self.assertIn(" $CHANGED\n", job)      # (all of them at night, and when asked)
            self.assertIn("fetch-depth: 0", job)
        with tempfile.NamedTemporaryFile() as engine:
            def files(*how):
                return {".".join(x.split(".")[:2]) for line in self.listed(*how) for x in line.split()}
            webkit = files("--webkit", "--engine", engine.name)
            rust = files("--engine", engine.name)
        # a file that drives the app's page and is in neither list is a page test that the app as it is
        # released never sees: these have no server of the app (the player of the web sample, two readers of texts, the site)
        site = "tests.test_site_pressed_560"
        none = {"tests.test_angles_app", "tests.test_ci_needs", "tests.test_pagekeys", "tests.test_web", "tests.test_web_still", site}
        self.assertIn(site, webkit)             # (an iPhone's browsers are all WebKit; §560)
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
        self.assertIn("RUST_TARGET=aarch64-apple-darwin;", app)
        self.assertIn('cp "$CARGO_TARGET_DIR/$RUST_TARGET/release/oncemore-core" ', app)
        named = []
        for name, job in ci_needs.ci_jobs(ci_text()).items():
            for m in re.finditer(r"--(?:engine|on-mac) (\S+)", job):
                before, built = job[:m.start()], set()
                if "cargo build --release --manifest-path rust/Cargo.toml" in before or "--no-skip tests.test_rust_parity" in before:
                    built.add("rust/target/release/oncemore-core")
                if "macos/build_app.sh" in before:
                    built.add("rust/target/aarch64-apple-darwin/release/oncemore-core")
                self.assertIn(m.group(1), built, name)
                named.append(name)
        self.assertEqual(set(named), {"ubuntu-app-rust", "macos", "macos-app"})

    def test_the_jobs_fit_at_the_same_time(self):
        """GitHub runs 20 jobs at a time on this plan, five of them on a Mac (§457): what a pull request starts. The
        Intel app, made when the app's own files change, takes five minutes of a Mac besides (§530)."""
        with open(os.path.join(ROOT, ".github", "workflows", "release.yml"), encoding="utf-8") as fh:
            rel = fh.read()
        self.assertEqual(len(json.loads(re.search(r"'pull_request' && '(\[.*?\])'", rel).group(1))), 1)
        jobs = {n: b for n, b in ci_needs.ci_jobs(ci_text()).items() if "if: github.event_name != 'pull_request'" not in b.split("steps:")[0]}
        macs = sum(len(ci_needs.parts(b)) for b in jobs.values() if "runs-on: macos" in b)
        self.assertEqual(macs, 5)
        self.assertLessEqual(sum(len(ci_needs.parts(b)) for n, b in jobs.items() if n != "what"), 20)      # (it is over before the Macs start)

    def test_what_a_mac_needs_is_kept(self):
        """Homebrew took three minutes of every Mac job to pour what it had poured in the run before (§530)."""
        with open(os.path.join(ROOT, "macos", "ci_tools.sh"), encoding="utf-8") as fh:
            script = fh.read()
        self.assertIn("ffmpeg-full xorriso libdvdnav libbluray", script)
        for name in ("macos", "macos-app"):
            job = ci_needs.ci_jobs(ci_text())[name]
            self.assertLess(job.index("actions/cache/restore@v4"), job.index("macos/ci_tools.sh install"))
            self.assertLess(job.index("macos/ci_tools.sh install"), job.index("actions/cache/save@v4"))
            self.assertLess(job.index("actions/cache/save@v4"), job.index("python -m oncemore doctor"))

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
