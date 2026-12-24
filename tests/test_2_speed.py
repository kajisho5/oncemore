"""Nothing is done twice (DECISIONS §505): what a program answered of a file that has not changed is kept, and asked
for again when the file changes. The programs are counted by tools/count_work.py. Needs ffmpeg and ffprobe, and
Playwright for the page's part."""

import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from .engine20 import ROOT, Case, main

sys.path.insert(0, os.path.join(ROOT, "tools"))
import count_work  # noqa: E402

HAS = shutil.which("ffmpeg") and shutil.which("ffprobe")


class Counting(Case):
    def disc(self, menus=3, titles=5):
        folder = self.folder()
        count_work.make_project(folder, menus, titles, seconds=3)
        return folder

    def counted(self, folder):
        engine = count_work.Counted(self.engine, folder)
        self.addCleanup(engine.close)
        return engine

    def did(self, engine, path, body=None, method=None):
        """(the answer, the programs started for it)"""
        with engine.work() as w:
            answer = engine.call(path, body, method)
        return answer, w

    def assertStarts(self, w, **n):
        self.assertEqual({k: w.of(k) for k in n}, n, [" ".join(c)[:300] for _, c in w.programs])


@unittest.skipUnless(HAS, "needs ffmpeg")
class TestAskedOnce(Counting):
    def test_the_check_of_the_menus(self):
        folder = self.disc()
        engine = self.counted(folder)
        first, w = self.did(engine, "/api/menu_check", {})
        self.assertGreater(w.of("ffmpeg"), 0)
        old = self.read(folder)
        # another label: that label is drawn, no file is asked about and no other label drawn
        p = self.read(folder)
        p["menus"][1]["buttons"][0]["label"] = "Another name"
        engine.call("/api/project", {"project": p}, "PUT")
        _, w = self.did(engine, "/api/menu_check", {})
        self.assertIn(w.of("ffmpeg"), (1, 2))
        self.assertStarts(w, ffprobe=0)
        self.assertFalse([c for _, c in w.programs if "concat=n=" in " ".join(c) and int(" ".join(c).split("concat=n=")[1].split()[0]) > 4])
        # the project as it was, but for a name no menu shows: nothing is started
        old["titles"][0]["name"] = "Something else"
        engine.call("/api/project", {"project": old}, "PUT")
        again, w = self.did(engine, "/api/menu_check", {})
        self.assertEqual((again["warnings"], w.starts), (first["warnings"], 0), w.programs)

    def test_the_preview_of_a_menu(self):
        folder = self.disc()
        engine = self.counted(folder)
        ask = {"project": self.read(folder), "menu": "m1", "button": None, "outline": True}
        first, w = self.did(engine, "/api/preview", ask)
        self.assertGreater(w.of("ffmpeg"), 2)
        again, w = self.did(engine, "/api/preview", ask)
        self.assertEqual((again, w.starts), (first, 0), w.programs)
        # another place for a label: the background and the thumbnails are not made again
        ask["project"]["menus"][0]["buttons"][-1]["x"] += 40
        moved, w = self.did(engine, "/api/preview", ask)
        self.assertNotEqual(moved, first)
        self.assertFalse([c for _, c in w.programs if c[-1].endswith(".png") and "-ss" in c], "a thumbnail was made again")
        self.assertStarts(w, ffprobe=0)
        # (and it is what an engine that has kept nothing gives)
        self.assertEqual(self.did(self.counted(folder), "/api/preview", ask)[0], moved)

    def test_a_changed_file_is_asked_about_again(self):
        folder = self.disc()
        engine = self.counted(folder)
        ask = {"project": self.read(folder), "menu": "m1", "button": None, "outline": True}
        first, _ = self.did(engine, "/api/preview", ask)
        # another picture and another recording under the names of the first, as old as they were
        for name, args in [("back.png", ["-f", "lavfi", "-i", "color=c=red:s=720x480", "-frames:v", "1"]),
                           ("t1.mp4", ["-f", "lavfi", "-i", "color=c=green:s=320x180:d=2", "-pix_fmt", "yuv420p"])]:
            path = os.path.join(folder, "media", name)
            self.ffmpeg(*args, path)
            os.utime(path, (1.7e9, 1.7e9))
        now, w = self.did(engine, "/api/preview", ask)
        self.assertNotEqual(now, first)
        self.assertEqual({os.path.basename(c[-1]) for n, c in w.programs if n == "ffprobe"}, {"t1.mp4"})
        self.assertEqual(self.did(self.counted(folder), "/api/preview", ask)[0], now)

    def test_the_font_is_read_once(self):
        folder = self.disc()
        engine = self.counted(folder)
        self.did(engine, "/api/menu_check", {})
        p = self.read(folder)
        p["titles"][0]["name"] = "Saved"
        _, w = self.did(engine, "/api/project", {"project": p}, "PUT")
        self.assertLess(w.read, 2 << 20)            # (a font for Japanese is some 20 MB)

    def test_a_build_measures_the_letters_once(self):
        folder = self.disc(2, 2)
        engine = self.counted(folder)
        with engine.work() as w:
            subprocess.run([self.engine, "cli", "build", folder, "-o", os.path.join(folder, "out"), "--fast"], env=engine.env,
                           stdin=subprocess.DEVNULL, capture_output=True, check=True)
        together = [c for _, c in w.programs if "concat=n=" in " ".join(c) and "rawvideo" in c]
        self.assertEqual(len(together), 1, [" ".join(c)[:300] for c in together])


@unittest.skipUnless(HAS, "needs ffmpeg")
class TestThePageAsksOnce(Counting):
    @contextlib.contextmanager
    def shown(self, folder):
        engine = self.counted(folder)

        class At:
            base = engine.base

            class app:
                token = engine.token
        with self.page(At) as page:
            page.wait_for_function("() => S.project && S.check")
            yield engine, page

    def test_the_flowchart_opened_again(self):
        asked = []
        with self.shown(self.disc()) as (_, page):
            page.on("request", lambda r: asked.append(r.url.split("/api/")[1].split("?")[0]) if "/api/" in r.url else None)
            boxes = "() => document.querySelectorAll('#flow svg [data-view], #flow svg g').length > 3"
            page.evaluate("() => select('flow', null)")
            page.wait_for_function(boxes)
            first = page.inner_html("#flow")
            page.evaluate("() => select('disc', null)")
            page.wait_for_function("() => !document.querySelector('#flow')")
            del asked[:]
            page.evaluate("() => select('flow', null)")
            page.wait_for_function(boxes)
            self.assertNotIn("graph", asked)
            self.assertEqual(page.inner_html("#flow"), first)
            # after an edit it is asked for again
            page.evaluate("() => commit((p) => { p.titles[0].name = 'Renamed'; })")
            page.wait_for_function("() => document.querySelector('#flow')?.textContent.includes('Renamed')")
            self.assertIn("graph", asked)

    def test_one_question_for_two_who_ask(self):
        asked = []
        with self.shown(self.disc()) as (_, page):
            page.on("request", lambda r: asked.append(r.url) if "/api/probe?" in r.url else None)
            same = page.evaluate("""async () => { S.probes = {};
              const [a, b] = await Promise.all([probe('media/t1.mp4'), probe('media/t1.mp4')]);
              return JSON.stringify(a) === JSON.stringify(b) && a.duration > 0; }""")
            self.assertTrue(same)
            self.assertEqual(len([u for u in asked if "t1.mp4" in u]), 1, asked)


class TestTheAppCarriesWhatItUses(Case):
    def test_the_engine_without_the_tests_driver_and_the_files_it_reads(self):
        with open(os.path.join(ROOT, "macos", "build_app.sh"), encoding="utf-8") as f:
            script = f.read()
        self.assertIn("--bin oncemore-core --no-default-features", script)
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["sh", os.path.join(ROOT, "tools", "data_files.sh"), tmp], check=True)
            files = [os.path.relpath(os.path.join(at, f), tmp) for at, _, names in os.walk(tmp) for f in names]
        self.assertIn("oncemore/gui/static/app.js", files)
        self.assertFalse([f for f in files if "webplayer" in f or "styleguide" in f], files)
        # (the web version's player comes from the engine itself, and the driver is the default elsewhere)
        with open(os.path.join(ROOT, "rust", "src", "work.rs"), encoding="utf-8") as f:
            self.assertIn('include_bytes!("../../oncemore/webplayer/player.js")', f.read())
        with open(os.path.join(ROOT, "rust", "Cargo.toml"), encoding="utf-8") as f:
            self.assertIn('default = ["parity"]', f.read())


if __name__ == "__main__":
    main()
