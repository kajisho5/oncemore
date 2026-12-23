"""What CI's Mac does with the app that is released (DECISIONS §508), as far as it can be tried anywhere.

macos/smoke_test.sh hands macos/app_tour.js to the app, which runs it in its page: a disc made, stopped on the way,
made to the end, and made again as a Blu-ray, on the buttons a person presses. Here the same script runs in the same
page in a browser, so that a change of the page that breaks it is seen before a Mac has built the app. And
macos/update_test.sh asks 1.6.31's own updater for the new app: its words and names are read here.
"""

import json
import os
import re
import shutil
import subprocess
import unittest

from .engine20 import ROOT, Case, main

RUN = """(body) => { const Async = Object.getPrototypeOf(async function () {}).constructor; return new Async(body)(); }"""


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class Tour(Case):
    def test_a_disc_made_stopped_and_made_again(self):
        folder = self.folder()
        self.video(os.path.join(folder, "media", "show.mp4"), seconds=40, size="1280x720", rate="30000/1001", picture="testsrc2")
        self.write(folder, {"version": 1,
                            "disc": {"label": "OUR_SHOW", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:main"},
                            "titles": [{"id": "show", "name": "Our show", "source": "media/show.mp4", "chapters": [0],
                                        "end_action": "menu:main"}],
                            "menus": [{"id": "main", "buttons": [{"id": "play", "label": "PLAY", "x": 120, "y": 220,
                                                                  "action": "title:show"}]}]})
        server = self.serve(folder)
        with self.page(server) as page:
            page.wait_for_selector(".nav-item")
            said = json.loads(page.evaluate(RUN, read("macos", "app_tour.js")))
        self.assertNotIn("failed", said, said)
        self.assertGreater(said["rows"], 4, said)
        self.assertIn("Stopped", said["stoppedWith"])
        self.assertLess(said["started"], said["stopped"])
        self.assertLess(said["stopped"], said["dvdMade"])
        for kind in ("dvd", "bluray"):
            self.assertTrue(said[kind].startswith(folder), said)
            self.assertGreater(os.path.getsize(said[kind]), 1 << 20, said)
        # what the app made is read back as a disc with its title
        self.assertRegex(self.cli("import-disc", "--list", said["dvd"]).stdout, r"^ +1 +0\.7 min +1 chapter\(s\) +NTSC 16:9 +ac3\n$")

    def test_the_tour_says_what_went_wrong(self):
        # (with a title and a menu: the tour waits for the project's rows first)
        folder = self.folder({"version": 1, "disc": {"label": "COVERED"}, "titles": [{"id": "show", "source": "media/show.mp4"}],
                              "menus": [{"id": "main", "buttons": [{"id": "play", "label": "PLAY", "x": 120, "y": 220, "action": "title:show"}]}]})
        server = self.serve(folder)
        with self.page(server) as page:
            page.wait_for_function("() => !!P()")
            page.add_style_tag(content='[data-lt="build"] { pointer-events: none; }')
            said = json.loads(page.evaluate(RUN, read("macos", "app_tour.js")))
        self.assertIn('[data-lt="build"] is under', said["failed"])


class Scripts(unittest.TestCase):
    def test_parse(self):
        bash = shutil.which("bash")
        self.assertIsNotNone(bash, "bash is needed")
        for name in ("smoke_test.sh", "update_test.sh"):
            r = subprocess.run([bash, "-n", os.path.join(ROOT, "macos", name)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, name + r.stderr)

    def test_the_app_runs_the_tour(self):
        swift = read("macos", "Oncemore", "main.swift")
        self.assertIn('ProcessInfo.processInfo.environment["ONCEMORE_SMOKE_SCRIPT"]', swift)
        # (only in a smoke test: the report is asked for first)
        self.assertLess(swift.index("guard let path = smokeResult, webView.url?.host"), swift.index("ONCEMORE_SMOKE_SCRIPT"))
        smoke = read("macos", "smoke_test.sh")
        self.assertIn('ONCEMORE_SMOKE_SCRIPT="$ROOT/macos/app_tour.js"', smoke)
        self.assertIn("these still run after the app is gone", smoke)

    def test_ci_updates_the_released_app(self):
        job = read(".github", "workflows", "ci.yml").split("\n  macos-app-rust:\n", 1)[1]
        self.assertIn("run: macos/update_test.sh dist/Oncemore.app", job)
        script = read("macos", "update_test.sh")
        self.assertIn("OLD=1.6.31", script)
        # the names a release gives its files are what the old app looks for
        release = read(".github", "workflows", "release.yml")
        self.assertIn("sha256sum Oncemore-*.zip", release)
        self.assertRegex(read("macos", "build_app.sh"), re.escape('ZIP="$OUT/Oncemore-$VERSION-$KIND.zip"'))


if __name__ == "__main__":
    main()
