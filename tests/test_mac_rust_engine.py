"""The Mac app on the Rust binary, step 7f: the build (DECISIONS §418).

ONCEMORE_ENGINE=rust builds the app with rust/'s oncemore-core in place of
Python; the default stays Python, what 1.x ships. The app starts the Rust
binary when the bundle carries it. macos/engine_check.py, which the smoke
test runs on the Rust binary, is checked here on the Python engine (the
server it copies) and on engines that answer wrongly."""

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

    def test_rust_is_the_default(self):
        script = read("macos", "build_app.sh")
        self.assertIn('ENGINE="${ONCEMORE_ENGINE:-rust}"', script)
        # (and the app can still be built as 1.x was)
        self.assertIn('if [ "$ENGINE" = python ] && [ -z "${NO_PYTHON:-}" ]; then', script)
        self.assertIn('cp -R "$ROOT/oncemore" "$APP/Contents/Resources/app/"', script)

    def test_rust_built_for_the_apps_mac(self):
        script = read("macos", "build_app.sh")
        # aarch64-apple-darwin and x86_64-apple-darwin, as the release builds
        self.assertIn("arm64) PBS_ARCH=aarch64;", script)
        self.assertIn("x86_64) PBS_ARCH=x86_64;", script)
        self.assertIn('RUST_TARGET="$PBS_ARCH-apple-darwin"', script)
        self.assertRegex(script, r"cargo build --release --locked --manifest-path \"\$ROOT/rust/Cargo.toml\" \\\n"
                                 r"\s+--target \"\$RUST_TARGET\" --bin oncemore-core")
        self.assertIn("MACOSX_DEPLOYMENT_TARGET=12.0", script)   # (as the app shell's -target)
        self.assertIn('"$APP/Contents/MacOS/oncemore-core"', script)
        self.assertIn('lipo -archs "$APP/Contents/MacOS/oncemore-core"', script)
        self.assertIn("the Rust build carries Python", script)

    def test_rust_binary_signed_with_the_hardened_runtime(self):
        script = read("macos", "build_app.sh")
        line = 'codesign --force --sign "$IDENTITY" --timestamp --options runtime "$APP/Contents/MacOS/oncemore-core"'
        self.assertIn(line, script)
        # (before the bundle, which seals it)
        self.assertLess(script.index(line), script.index('codesign "${SIGN_OPTS[@]}" "$APP"\n'))
        self.assertNotIn("--entitlements", line)

    def test_the_data_files_copied(self):
        # the same find as build_app.sh: what the Rust engine is given
        r = subprocess.run(["find", "oncemore", "-path", "oncemore/_vendor", "-prune", "-o",
                            "-type", "f", "!", "-name", "*.py", "!", "-name", "*.pyc",
                            "!", "-path", "*/__pycache__/*", "-print"],
                           cwd=ROOT, capture_output=True, text=True, check=True)
        files = set(r.stdout.split())
        self.assertIn("oncemore/gui/static/index.html", files)
        self.assertIn("oncemore/project.schema.json", files)
        self.assertFalse([f for f in files if f.endswith(".py") or "_vendor" in f], files)
        self.assertIn("! -name '*.py' ! -name '*.pyc' ! -path '*/__pycache__/*' -print",
                      read("macos", "build_app.sh"))


class TestApp(unittest.TestCase):
    def test_the_app_starts_the_rust_engine_when_bundled(self):
        swift = read("macos", "Oncemore", "main.swift")
        self.assertIn('let url = dir.appendingPathComponent("oncemore-core")', swift)
        self.assertIn('process.arguments = ["gui", projectDir.path, "--no-browser", "--lifeline"]', swift)
        rust = swift.index("if let rust = ServerProcess.rustEngine {")
        python = swift.index("} else if FileManager.default.isExecutableFile(atPath: bundledPython.path) {")
        self.assertLess(rust, python)
        # the Python as before
        self.assertIn('process.arguments = ["-s", "-m", "oncemore", "gui", projectDir.path, "--no-browser"]',
                      swift)
        # its data files and the app's own ffmpeg, unless the person chose one
        self.assertIn('env["ONCEMORE_GUI_STATIC"] = appDir.appendingPathComponent("oncemore/gui/static").path',
                      swift)
        self.assertIn("if env[key] == nil, FileManager.default.isExecutableFile(atPath: own.path) {", swift)
        # the smoke result says which engine ran
        self.assertIn('said["engine"] = self.server?.engine ?? "none"', swift)

    def test_ci_builds_and_smoke_tests_the_rust_app(self):
        ci = read(".github", "workflows", "ci.yml")
        job = ci.split("\n  macos-app-rust:\n", 1)[1]
        self.assertIn("ONCEMORE_ENGINE: rust", job)
        self.assertIn("rustup default stable", job)
        self.assertIn("run: macos/smoke_test.sh dist/Oncemore.app", job)
        # the Python app's job is as it was
        python_job = ci.split("\n  macos-app:\n", 1)[1].split("\n  # The app on the Rust engine", 1)[0]
        self.assertIn("ONCEMORE_ENGINE: python", python_job)

    def test_smoke_test_of_the_rust_app(self):
        smoke = read("macos", "smoke_test.sh")
        block = smoke.split('if [ -x "$APP/Contents/MacOS/oncemore-core" ]; then', 1)[1].split("\nfi\n", 1)[0]
        self.assertIn('python3 "$ROOT/macos/engine_check.py"', block)
        self.assertIn('ONCEMORE_GUI_STATIC="$APP/Contents/Resources/app/oncemore/gui/static"', block)
        self.assertIn("the app carries Python", block)
        self.assertIn('pgrep -P "$PID" -l -f oncemore-core', block)
        self.assertIn('assert r.get("engine") == "rust", r', block)

    def test_a_release_builds_rust_unless_asked(self):
        rel = read(".github", "workflows", "release.yml")
        self.assertIn("ONCEMORE_ENGINE: ${{ inputs.engine || 'rust' }}", rel)
        dispatch = rel.split("workflow_dispatch:", 1)[1].split("permissions:", 1)[0]
        self.assertRegex(dispatch, r"engine:\n(\s+.*\n)*?\s+default: rust")
        # (a pushed tag has no inputs: its engine is Rust too, with the toolchain and the source it needs)
        self.assertNotRegex(rel, r"(?<!\()inputs\.engine ==")
        self.assertEqual(rel.count("(inputs.engine || 'rust') == 'rust'"), 4)

    def test_documented(self):
        self.assertIn("ONCEMORE_ENGINE=rust", read("README.md"))
        self.assertIn("ONCEMORE_ENGINE=rust", read("README.ja.md"))
        self.assertTrue(re.search(r"(?m)^## 418\. ", read("docs", "DECISIONS.md")))


if __name__ == "__main__":
    unittest.main()
