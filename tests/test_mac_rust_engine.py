"""The Mac app and its engine, the program built from rust/ (DECISIONS §418,
§491): the build, what the app starts, and the smoke test. The app was built on
the Python of 1.x too until §564. macos/engine_check.py, which the smoke test
runs on the engine, is checked here on the Python package (the server the Rust
one copies) and on engines that answer wrongly."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECK = os.path.join(ROOT, "macos", "engine_check.py")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class TestEngineCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.project = os.path.join(self.tmp, "Sample Project")
        shutil.copytree(os.path.join(ROOT, "examples", "basic"), self.project)
        self.env = dict(os.environ, ONCEMORE_CONFIG=os.path.join(self.tmp, "config"),
                        PYTHONPATH=ROOT)

    def run_check(self, *engine):
        return subprocess.run([sys.executable, CHECK, self.project, *engine],
                              capture_output=True, text=True, env=self.env, timeout=120)

    def fake(self, body):
        """An engine: a Python script that takes `gui DIR --no-browser`."""
        path = os.path.join(self.tmp, "fake_engine.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(body))
        return [sys.executable, path]

    def test_the_python_engine_passes(self):
        r = self.run_check(sys.executable, "-m", "oncemore")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"startup: http://127\.0\.0\.1:\d+/ with a token")
        self.assertIn("static: / is index.html", r.stdout)
        self.assertIn("token: refused without it", r.stdout)
        self.assertIn("state: the project read and checked, 3 missing files named", r.stdout)

    def test_no_url_line_fails(self):
        r = self.run_check(*self.fake("print('starting'); print('done')\n"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("printed no URL line", r.stderr)
        self.assertIn("starting", r.stderr)

    def test_a_server_without_the_token_check_fails(self):
        # every request answered 200 with the page: the token is not checked
        index = os.path.join(ROOT, "oncemore", "gui", "static", "index.html")
        r = self.run_check(*self.fake(f"""
            import http.server
            page = open({index!r}, "rb").read()
            class H(http.server.BaseHTTPRequestHandler):
                def answer(self):
                    self.send_response(200); self.end_headers(); self.wfile.write(page)
                do_GET = do_POST = answer
                def log_message(self, *a): pass
            s = http.server.HTTPServer(("127.0.0.1", 0), H)
            print(f"http://127.0.0.1:{{s.server_address[1]}}/#token=abc", flush=True)
            s.serve_forever()
            """))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("static: / is index.html", r.stdout)
        self.assertIn("state without the token -> 200", r.stderr)

    def test_a_wrong_page_fails(self):
        r = self.run_check(*self.fake("""
            import http.server
            class H(http.server.BaseHTTPRequestHandler):
                def do_GET(self):
                    self.send_response(200); self.end_headers(); self.wfile.write(b"<html></html>")
                def log_message(self, *a): pass
            s = http.server.HTTPServer(("127.0.0.1", 0), H)
            print(f"http://127.0.0.1:{s.server_address[1]}/#token=abc", flush=True)
            s.serve_forever()
            """))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("GET / is not oncemore/gui/static/index.html", r.stderr)


class TestBuild(unittest.TestCase):
    def test_scripts_parse(self):
        bash = shutil.which("bash")
        if bash is None:
            self.fail("bash is needed")
        for name in ("build_app.sh", "smoke_test.sh"):
            r = subprocess.run([bash, "-n", os.path.join(ROOT, "macos", name)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, name + r.stderr)

    def test_there_is_one_engine(self):
        """The app is built on one engine, in every place that builds or starts it: nothing chooses (§564)."""
        for where in (("macos", "build_app.sh"), ("macos", "Oncemore", "main.swift"), (".github", "workflows", "ci.yml"),
                      (".github", "workflows", "release.yml"), ("README.md",), ("README.ja.md",), ("docs", "REBUILDING.md")):
            text = read(*where)
            for word in ("ONCEMORE_ENGINE", "python-build-standalone", "python/bin/python3", "PYTHONPATH\"]", "inputs.engine"):
                self.assertNotIn(word, text, where)
        script = read("macos", "build_app.sh")
        self.assertIn("the app carries Python", script)      # (it is looked for in what was built)
        self.assertNotIn('cp -R "$ROOT/oncemore"', script)

    def test_rust_built_for_the_apps_mac(self):
        script = read("macos", "build_app.sh")
        # aarch64-apple-darwin and x86_64-apple-darwin, as the release builds
        self.assertIn("arm64) RUST_TARGET=aarch64-apple-darwin;", script)
        self.assertIn("x86_64) RUST_TARGET=x86_64-apple-darwin;", script)
        self.assertRegex(script, r"cargo build --release --locked --manifest-path \"\$ROOT/rust/Cargo.toml\" \\\n"
                                 r"\s+--target \"\$RUST_TARGET\" --bin oncemore-core")
        self.assertIn("MACOSX_DEPLOYMENT_TARGET=12.0", script)   # (as the app shell's -target)
        self.assertIn('"$APP/Contents/MacOS/oncemore-core"', script)
        self.assertIn('lipo -archs "$APP/Contents/MacOS/oncemore-core"', script)

    def test_rust_binary_signed_with_the_hardened_runtime(self):
        script = read("macos", "build_app.sh")
        line = 'codesign --force --sign "$IDENTITY" --timestamp --options runtime "$APP/Contents/MacOS/oncemore-core"'
        self.assertIn(line, script)
        # (before the bundle, which seals it)
        self.assertLess(script.index(line), script.index('codesign "${SIGN_OPTS[@]}" "$APP"\n'))
        self.assertNotIn("--entitlements", line)

    def test_the_data_files_copied(self):
        # what the Rust engine is given, on a Mac and on Linux (§557)
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["sh", os.path.join(ROOT, "tools", "data_files.sh"), tmp], check=True)
            files = {os.path.relpath(os.path.join(at, f), tmp) for at, _, names in os.walk(tmp) for f in names}
        self.assertIn("oncemore/gui/static/index.html", files)
        self.assertIn("oncemore/project.schema.json", files)
        self.assertFalse([f for f in files if f.endswith(".py") or "_vendor" in f], files)
        for script in (("macos", "build_app.sh"), ("tools", "linux_package.sh")):
            self.assertRegex(read(*script), r"(?m)^\s*sh .*tools/data_files\.sh")


class TestApp(unittest.TestCase):
    def test_the_app_starts_its_engine(self):
        swift = read("macos", "Oncemore", "main.swift")
        self.assertIn('process.executableURL = Bundle.main.executableURL!.deletingLastPathComponent()'
                      '.appendingPathComponent("oncemore-core")', swift)
        self.assertIn('process.arguments = ["gui", projectDir.path, "--no-browser", "--lifeline"]', swift)
        self.assertEqual(swift.count("process.arguments = "), 1)
        # its data files and the app's own ffmpeg, unless the person chose one
        self.assertIn('env["ONCEMORE_GUI_STATIC"] = res.appendingPathComponent("app/oncemore/gui/static").path', swift)
        self.assertIn("if env[key] == nil, FileManager.default.isExecutableFile(atPath: own.path) {", swift)
        # the smoke result says that it ran
        self.assertIn('said["engine"] = self.server == nil ? "none" : "rust"', swift)

    def test_ci_builds_and_smoke_tests_the_app(self):
        job = read(".github", "workflows", "ci.yml").split("\n  macos-app:\n", 1)[1]
        self.assertLess(job.index("rustup default stable"), job.index("run: macos/build_app.sh"))
        self.assertLess(job.index("run: macos/build_app.sh"), job.index("run: macos/smoke_test.sh dist/Oncemore.app"))
        self.assertNotIn("if: github.event_name", job.split("steps:", 1)[0])      # (at every change)

    def test_smoke_test_of_the_app(self):
        smoke = read("macos", "smoke_test.sh")
        self.assertIn('python3 "$ROOT/macos/engine_check.py"', smoke)
        self.assertIn('ONCEMORE_GUI_STATIC="$APP/Contents/Resources/app/oncemore/gui/static"', smoke)
        self.assertIn("the app carries Python", smoke)
        self.assertIn('pgrep -P "$PID" -l -f oncemore-core', smoke)
        self.assertIn('assert r.get("engine") == "rust", r', smoke)

    def test_a_release_has_the_engine_and_its_source(self):
        rel = read(".github", "workflows", "release.yml")
        app = rel.split("\n  app:\n", 1)[1].split("\n  linux:\n", 1)[0]
        self.assertLess(app.index("rustup default stable"), app.index("run: macos/build_app.sh"))
        self.assertIn("run: python3 tools/source_archive.py -o dist/engine-source", app)
        self.assertEqual(rel.count("name: engine-source\n"), 2)      # (kept by one job, taken by the other)
        self.assertNotIn("if:", rel.split("\n  linux:\n", 1)[1].split("strategy:", 1)[0])


if __name__ == "__main__":
    unittest.main()
