"""Where a person's work is, nothing of theirs is lost (DECISIONS §517): a project file changed by two at once, an output
that is named like one of the project's own files, a folder with something else in it. Both engines, each command as a
person gives it."""

import contextlib
import functools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

from oncemore.project import PROJECT_FILENAME
from tests import test_gui
from tests.engine20 import ENGINE
from tests.standins import Programs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def both(test):
    """The test, with each engine."""
    @functools.wraps(test)
    def run(self):
        for engine in ENGINES:
            with self.subTest(engine):
                self.fresh(engine)
                test(self)
    return run


ENGINES = {"python": [sys.executable, "-m", "oncemore"], **({"rust": [os.path.abspath(ENGINE), "cli"]} if ENGINE else {})}


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class TestWrites(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kept = tempfile.mkdtemp(prefix="oncemore-517-kept-")
        cls.addClassCleanup(shutil.rmtree, cls.kept, True)
        cls.video = os.path.join(cls.kept, "one.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x90:r=25:d=2", "-f", "lavfi", "-i", "sine=440:duration=2",
                        "-c:v", "mpeg4", "-c:a", "aac", "-shortest", cls.video], check=True)

    def fresh(self, engine):
        """A project of its own, and the engine its commands are given to."""
        self.engine, self.top = engine, os.path.realpath(tempfile.mkdtemp(prefix="oncemore-517-"))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.dir = os.path.join(self.top, "show")
        os.makedirs(os.path.join(self.dir, "media"))
        shutil.copy(self.video, os.path.join(self.dir, "media", "t1.mp4"))
        self.file = os.path.join(self.dir, PROJECT_FILENAME)
        self.put({"version": 1, "disc": {"label": "SHOW", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"},
                  "titles": [{"id": "t1", "name": "One", "source": "media/t1.mp4", "end_action": "stop"}]})

    def put(self, project, path=None):
        with open(path or self.file, "w", encoding="utf-8") as f:
            json.dump(project, f)

    def read(self):
        with open(self.file, encoding="utf-8") as f:
            return json.load(f)

    def run_(self, *args, **more):
        return subprocess.run([*ENGINES[self.engine], *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=ROOT,
                              timeout=300, env=dict(os.environ, HOME=self.top), **more)

    def refused(self, says, *args):
        """The command is refused in words, before anything is made or changed."""
        was = self.state()
        r = self.run_(*args)
        self.assertNotEqual(r.returncode, 0, (args, r.stdout))
        self.assertIn(says, r.stderr)
        self.assertNotIn("Traceback", r.stderr + r.stdout)
        self.assertEqual(self.state(), was)
        return r

    def state(self):
        """Every file there is, and what is in it."""
        out = {}
        for base, _, names in os.walk(self.top):
            for n in names:
                with contextlib.suppress(OSError), open(os.path.join(base, n), "rb") as f:
                    out[os.path.relpath(os.path.join(base, n), self.top)] = f.read()
        return out

    # -- an output
    @both
    def test_an_output_never_takes_the_place_of_a_file_the_project_uses(self):
        media, video = os.path.join(self.dir, "media"), os.path.join(self.dir, "media", "t1.mp4")
        used = "is a file this project uses"
        for target in (video, self.file, os.path.join(self.dir, "output", "..", "media", "t1.mp4")):
            self.refused(used, "iso", self.dir, "-o", target, "--fast")
        self.refused(used, "export-mp4", self.dir, "-o", media)                 # (it would write <title>.mp4 there)
        self.refused(used, "export-mp4", self.dir, "-o", video, "--joined")
        self.refused(used, "export-chapters", self.dir, "-o", self.file)
        # through a link, and by a folder that holds it
        os.symlink(media, os.path.join(self.top, "link"))
        self.refused(used, "iso", self.dir, "-o", os.path.join(self.top, "link", "t1.mp4"), "--fast")
        os.makedirs(os.path.join(self.dir, "VIDEO_TS"))
        shutil.move(video, os.path.join(self.dir, "VIDEO_TS", "t1.mp4"))
        self.put(dict(self.read(), titles=[{"id": "t1", "name": "One", "source": "VIDEO_TS/t1.mp4", "end_action": "stop"}]))
        self.refused("would be replaced, and", "build", self.dir, "-o", self.dir, "--fast")

    @both
    def test_a_folder_is_named_for_a_file(self):
        """Said at once, with a name to give it: not after everything was encoded."""
        out = os.path.join(self.top, "out")
        os.makedirs(out)
        for where in (out, out + os.sep):
            r = self.refused("is a folder, and one file is written", "iso", self.dir, "-o", where, "--fast")
            self.assertIn("SHOW.iso", r.stderr)
        self.refused("is a file, not a folder", "build", self.dir, "-o", os.path.join(self.file, "disc"), "--fast")

    @both
    def test_what_a_folder_has_in_it_stays(self):
        out = os.path.join(self.top, "out")
        os.makedirs(out)
        with open(os.path.join(out, "letter.txt"), "w", encoding="utf-8") as f:
            f.write("mine")
        r = self.refused("has other files in it (letter.txt)", "build", self.dir, "-o", out, "--format", "web", "--fast")
        self.assertIn("Choose a new folder", r.stderr)
        # a build works in a folder of its own in the one it is told
        r = self.run_("iso", self.dir, "-o", os.path.join(self.top, "show.iso"), "--build-dir", out, "--fast")
        self.assertEqual((r.returncode, os.listdir(out)), (0, ["letter.txt"]), r.stderr)
        # a web version made here takes the place of the one before
        new = os.path.join(self.top, "web")
        for _ in range(2):
            r = self.run_("build", self.dir, "-o", new, "--format", "web", "--fast")
            self.assertEqual(r.returncode, 0, r.stderr)

    @both
    def test_a_camera_s_card_keeps_its_recordings(self):
        card = os.path.join(self.top, "card")
        bdmv = os.path.join(card, "PRIVATE", "AVCHD", "BDMV")
        os.makedirs(bdmv)
        with open(os.path.join(bdmv, "INDEX.BDM"), "wb") as f:
            f.write(b"INDX0100" + bytes(100))
        r = self.run_("build", self.dir, "-o", card, "--format", "avchd", "--fast")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("recordings oncemore did not make", r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(bdmv, "INDEX.BDM")))

    @both
    def test_a_list_of_names_filled_in_is_not_emptied(self):
        names = os.path.join(self.top, "names.xlsx")
        for _ in range(2):                      # (an empty one is made again)
            self.assertEqual(self.run_("chapters", "--template", names).returncode, 0)
        with open(names, "ab") as f:
            f.write(b"filled in")
        self.refused("is there already", "chapters", "--template", names)
        self.refused("is there already", "chapters", "--template", self.file)

    # -- the project file
    def chapters(self, name, text="One"):
        path = os.path.join(self.top, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"00:00:00 {text}\n00:00:01 {text} two\n")
        return path

    @both
    def test_changed_by_many_at_once(self):
        """Eight commands at the same moment, each for a title of its own: none is lost."""
        ids = [f"t{n}" for n in range(1, 9)]
        self.put(dict(self.read(), titles=[{"id": i, "name": i, "source": "media/t1.mp4", "end_action": "stop"} for i in ids]))
        runs = [threading.Thread(target=self.run_, args=("import-chapters", self.dir, self.chapters(i + ".txt", i), "--title", i)) for i in ids]
        for r in runs:
            r.start()
        for r in runs:
            r.join()
        got = {t["id"]: [c.get("name") if isinstance(c, dict) else c for c in t.get("chapters", [])] for t in self.read()["titles"]}
        self.assertEqual(got, {i: [i, i + " two"] for i in ids})
        self.assertEqual([n for n in os.listdir(self.dir) if n.endswith(".tmp")], [])

    @both
    def test_a_link_to_the_project_stays_one(self):
        real = os.path.join(self.top, "shared.json")
        shutil.move(self.file, real)
        os.symlink(real, self.file)
        r = self.run_("import-chapters", self.dir, self.chapters("a.txt"))
        self.assertEqual((r.returncode, os.path.islink(self.file)), (0, True), r.stderr)
        with open(real, encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["titles"][0]["chapters"]), 2)
        # (the version before it is kept, as the app keeps it)
        kept = os.path.join(self.dir, ".oncemore-backup")
        with open(os.path.join(kept, os.listdir(kept)[0]), encoding="utf-8") as f:
            self.assertNotIn("chapters", json.load(f)["titles"][0])

    def test_the_app_saves_where_a_link_leads(self):
        self.fresh(None)
        real = os.path.join(self.top, "shared.json")
        shutil.move(self.file, real)
        os.symlink(real, self.file)
        server = test_gui.GuiServer(self.dir)
        self.addCleanup(server.close)
        now = server.call("/api/state")[1]
        code, _ = server.call("/api/project", "PUT", {"project": dict(now["project"], menus=[]), "rev": now["rev"], "dir": self.dir})
        self.assertEqual((code, os.path.islink(self.file)), (200, True))
        with open(real, encoding="utf-8") as f:
            self.assertIn("menus", json.load(f))

    @both
    def test_what_changed_while_a_recording_was_heard_stays(self):
        """`chapters --write` listens for minutes; the title renamed and a second one added meanwhile are still there."""
        programs = Programs(self)
        programs.put("ffmpeg", "if 'silencedetect' in ' '.join(args) or 'pipe:1' in args or '-' in args:\n    hold('listens')\nreal()\n")
        names = os.path.join(self.top, "names.csv")
        with open(names, "w", encoding="utf-8") as f:
            f.write("Name\nFirst\n")
        with subprocess.Popen([*ENGINES[self.engine], "chapters", self.dir, "--names", names, "--write", "--no-menu"], cwd=ROOT,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=dict(os.environ, HOME=self.top)) as p:
            programs.at("listens")
            now = self.read()
            now["titles"][0]["name"] = "Renamed"
            now["titles"].append({"id": "t2", "name": "Two", "source": "media/t1.mp4", "end_action": "stop"})
            self.put(now)
            programs.go("listens")
            said = p.stdout.read()
        got = self.read()["titles"]
        self.assertEqual([t["name"] for t in got], ["Renamed", "Two"], said)
        self.assertIn("First", json.dumps(got[0]["chapters"]), said)


if __name__ == "__main__":
    unittest.main()
