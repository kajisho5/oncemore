"""A file that is damaged, cut off or of another kind than asked for is said in words, and never ends the app, a queue or
a blank disc (DECISIONS §517). Both engines, each command as a person gives it."""

import csv
import json
import os
import shutil
import subprocess
import unittest

from tests import test_gui
from tests.both import ENGINES, ROOT, Engines, both
from tests.standins import MAC, WRITER, Programs


class TestBadFiles(Engines):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # a DVD of two titles, as an image and as a folder
        show = os.path.join(cls.kept, "show")
        os.makedirs(os.path.join(show, "media"))
        shutil.copy(cls.video, os.path.join(show, "media", "t1.mp4"))
        with open(os.path.join(show, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "SHOW", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"},
                       "titles": [{"id": i, "name": i, "source": "media/t1.mp4", "end_action": "stop"} for i in ("t1", "t2")]}, f)
        cls.iso, cls.dvd = os.path.join(cls.kept, "show.iso"), os.path.join(cls.kept, "dvd")
        for args in (["iso", show, "-o", cls.iso], ["build", show, "-o", cls.dvd]):
            subprocess.run([*ENGINES["python"], *args, "--fast"], cwd=ROOT, check=True, capture_output=True)

    def cut(self, name, part):
        """The first `part` of the image."""
        path = os.path.join(self.top, name)
        with open(self.iso, "rb") as f, open(path, "wb") as g:
            g.write(f.read(int(os.path.getsize(self.iso) * part)))
        return path

    # -- a disc read back
    @both
    def test_an_image_copied_by_half_is_not_read_as_a_shorter_disc(self):
        cut = self.cut("cut.iso", 0.5)
        for args in ((cut, "--list"), (cut, os.path.join(self.top, "new"))):
            r = self.refused("cut.iso is incomplete: the file ends before the disc does", "import-disc", *args)
            self.assertIn("Copy or make the image again", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.top, "new")))
        self.assertEqual(self.run_("import-disc", self.iso, "--list").returncode, 0)

    @both
    def test_a_damaged_ifo_is_read_from_the_copy_the_disc_has_of_it(self):
        disc = os.path.join(self.top, "disc")
        shutil.copytree(self.dvd, disc)
        ts = os.path.join(disc, "VIDEO_TS")
        whole = self.run_("import-disc", disc, "--list").stdout
        for name in ("VIDEO_TS", "VTS_01_0"):
            with open(os.path.join(ts, name + ".IFO"), "rb") as f:
                ifo = f.read()
            for damaged in (ifo[:100], ifo[:3000], bytes(len(ifo))):
                with open(os.path.join(ts, name + ".IFO"), "wb") as f:
                    f.write(damaged)
                r = self.run_("import-disc", disc, "--list")
                self.assertEqual((r.returncode, r.stdout), (0, whole), (name, len(damaged), r.stderr))
            with open(os.path.join(ts, name + ".IFO"), "wb") as f:
                f.write(ifo[:100])
            with open(os.path.join(ts, name + ".BUP"), "wb") as f:
                f.write(ifo[:100])
            self.refused(f"{name}.IFO is damaged", "import-disc", disc, "--list")
            for end in (".IFO", ".BUP"):
                with open(os.path.join(ts, name + end), "wb") as f:
                    f.write(ifo)

    @both
    def test_a_cut_vob_leaves_nothing_behind(self):
        disc = os.path.join(self.top, "disc")
        shutil.copytree(self.dvd, disc)
        with open(os.path.join(disc, "VIDEO_TS", "VTS_01_1.VOB"), "r+b") as f:
            f.truncate(os.path.getsize(f.name) // 2)
        self.refused("its cells go past the end", "import-disc", disc, os.path.join(self.top, "new"))
        self.assertFalse(os.path.exists(os.path.join(self.top, "new", "media")))

    # -- a blank disc
    @both
    def test_what_is_no_whole_image_uses_up_no_blank_disc(self):
        programs = Programs(self)
        programs.put(WRITER)
        for name, text in (("empty.iso", b""), ("text.iso", b"a letter\n" * 200_000)):
            with open(os.path.join(self.top, name), "wb") as f:
                f.write(text)
            r = self.refused(f"{name} is not a disc image", "burn", os.path.join(self.top, name), "--device", "/dev/null")
            self.assertIn("Choose the .iso file", r.stderr)
        self.refused("cut.iso is incomplete", "burn", self.cut("cut.iso", 0.8), "--device", "/dev/null")
        if not MAC:
            self.refused("the image ends before it", "burn", self.iso, "--device", "/dev/null", "--layer-break", "99999999999999999999",
                         *(["--no-try"] if self.engine == "rust" else []))
        self.assertEqual([c for c in programs.calls(WRITER) if "-Z" in c or "burn" in c and "-list" not in c], [])

    # -- a text nested deeply, a mark at its beginning, half a character
    @both
    def test_a_text_nested_a_thousand_deep(self):
        for n in (1000, 50_000):
            with open(self.file, "w", encoding="utf-8") as f:
                f.write('{"version": 1, "disc": ' + "[" * n + "]" * n + "}")
            # (Python reads the first of them, and it is no project)
            self.refused("nested too deeply" if self.engine == "rust" or n > 1000 else "", "validate", self.dir)
            path = os.path.join(self.top, "deep.xml")
            with open(path, "w", encoding="utf-8") as f:
                f.write("<Chapters>" + "<EditionEntry>" * n + "</EditionEntry>" * n + "</Chapters>")
            self.put({"version": 1, "disc": {"label": "A", "standard": "NTSC", "aspect": "16:9"},
                      "titles": [{"id": "t1", "source": "media/t1.mp4"}]})
            self.refused("", "import-chapters", self.dir, path)

    def test_the_app_outlives_a_text_nested_a_thousand_deep(self):
        self.fresh(None)
        server = test_gui.GuiServer(self.dir)
        self.addCleanup(server.close)
        for n in (900, 50_000):
            # (Python saves the first, as any project that is not whole yet)
            text = '{"dir": %s, "project": %s}' % (json.dumps(self.dir), '{"a": ' * n + "1" + "}" * n)
            code = server.call("/api/project", "PUT", raw=text.encode())[0]
            self.assertTrue(400 <= code < 500 or n == 900 and code == 200, (n, code))
            self.assertEqual(server.call("/api/state")[0], 200)
        xml = ("<Chapters>" + "<EditionEntry>" * 1000 + "</EditionEntry>" * 1000 + "</Chapters>").encode()
        self.assertGreaterEqual(server.call("/api/chapter_file?title=t1", "POST", raw=xml)[0], 400)
        self.assertEqual(server.call("/api/state")[0], 200)

    @both
    def test_a_project_an_editor_marked(self):
        with open(self.file, encoding="utf-8") as f:
            text = f.read()
        with open(self.file, "w", encoding="utf-8-sig") as f:
            f.write(text)
        r = self.run_("validate", self.dir)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_half_a_character(self):
        if "rust" not in ENGINES:
            self.skipTest("needs the Rust engine")
        self.fresh("rust")
        with open(self.file, encoding="utf-8") as f:
            text = f.read()
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(text.replace('"One"', '"O\\ud83dne"'))
        self.refused("invalid JSON at line 1 column", "validate", self.dir)
        self.refused("a damaged character", "validate", self.dir)

    # -- a file where a folder is needed, and the other way round
    @both
    def test_each_command_says_what_is_wrong_with_a_path(self):
        a_file, a_folder = os.path.join(self.top, "a.txt"), os.path.join(self.top, "folder")
        os.makedirs(a_folder)
        with open(a_file, "w", encoding="utf-8") as f:
            f.write("00:00:00 One\n")
        loop = os.path.join(self.top, "loop")
        os.symlink(loop, loop)
        for says, args in (
                ("is a folder, not a file", ("import-chapters", self.dir, a_folder)),
                ("is a folder, and one file is written", ("export-chapters", self.dir, "-o", a_folder)),
                ("is a folder, and one file is written", ("chapters", "--template", a_folder)),
                ("is a file, not a folder", ("print-files", self.dir, "-o", a_file)),
                ("is a file, not a folder", ("build", self.dir, "-o", a_file, "--fast")),
                ("is a file, not a folder", ("export-mp4", self.dir, "-o", os.path.join(a_file, "x"))),
                ("is a file, not a folder", ("new", a_file)),
                ("is a file, not a folder", ("testdisc", a_file)),
                ("is a file, not a folder", ("import-disc", self.iso, a_file)),
                ("the name is too long", ("new", os.path.join(self.top, "a" * 256))),
                ("a link that leads back to itself", ("import-chapters", self.dir, loop)),
                ("does not exist", ("export-chapters", self.dir, "-o", os.path.join(self.top, "none", "x.xml")))):
            with self.subTest(args[0]):
                r = self.refused(says, *args)
                self.assertRegex(r.stderr, "try again|Give the file a name too: ")

    # -- what a menu shows
    @both
    def test_a_name_with_a_sign_another_font_draws(self):
        """The labels are measured with the font that draws them, so the program's own buttons never run into each other."""
        names = [f"\u2764 Beethoven Symphony No. {n} in D" for n in range(9, 13)]
        self.put(dict(self.read(), titles=[{"id": "t1", "name": "One", "source": "media/t1.mp4", "end_action": "stop",
                                            "chapters": [{"time": k / 4, "name": n} for k, n in enumerate(names)],
                                            "auto_chapter_menu": True}]))
        r = self.run_("validate", self.dir)
        if "no installed font can draw" in r.stderr or "cannot draw emoji" in r.stderr:
            self.skipTest("no font here draws the sign")
        self.assertEqual(r.returncode, 0, r.stderr)

    @both
    def test_a_button_of_a_picture_alone_in_a_project_divided_in_two(self):
        self.put({"version": 1, "disc": {"label": "SHOW", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:m"},
                  "titles": [{"id": i, "name": f"Film {i}", "source": "media/t1.mp4", "end_action": "menu:m",
                              "chapters": [0, {"time": 1, "name": f"Second {i}"}]} for i in ("t1", "t2")],
                  "menus": [{"id": "m", "buttons": [{"id": f"b{k}", "x": 80 + 220 * k, "y": 200, "action": a, "thumbnail": {"x": 80 + 220 * k, "y": 80, "w": 160, "h": 90}}
                                                    for k, a in enumerate(("title:t1", "title:t2", "chapter:t2:2"))]}]})
        r = self.run_("split-disc", self.dir, "--even-if-fits", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        labels = []
        for n in (1, 2):
            folder = next(os.path.join(b, f) for b, _, fs in os.walk(self.top) for f in fs if f"disc{n}" in b.replace("-", "").lower()
                          and f.endswith(".oncemore.json"))
            with open(folder, encoding="utf-8") as f:
                labels.append([b.get("label") for b in json.load(f)["menus"][0]["buttons"]])
        self.assertEqual(labels, [[None, "Film t2", "Second t2"], ["Film t1", None, None]])

    def test_a_folder_with_a_percent_sign(self):
        """"100%done": a picture in it is one file, not a numbered row of them."""
        if "rust" not in ENGINES:
            self.skipTest("needs the Rust engine")
        self.fresh("rust")
        folder = os.path.join(self.top, "100%done")
        shutil.move(self.dir, folder)
        self.dir, self.file = folder, os.path.join(folder, "project.oncemore.json")
        for name in ("bg.png", "p%03d.png"):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=720x480", "-frames:v", "1",
                            os.path.join(self.top, "bg.png")], check=True)
            shutil.move(os.path.join(self.top, "bg.png"), os.path.join(folder, "media", name))
            self.put(dict(self.read(), menus=[{"id": "m", "background": f"media/{name}",
                                               "buttons": [{"id": "b", "label": "Play", "x": 100, "y": 200, "action": "title:t1"}]}]))
            r = self.run_("validate", self.dir)
            self.assertEqual(r.returncode, 0, r.stderr)
            out = os.path.join(self.top, "m%d.png")
            r = self.run_("preview-menu", self.dir, "-o", out)
            self.assertEqual((r.returncode, os.path.isfile(out)), (0, True), r.stderr)
            os.remove(out)
        r = self.run_("build", self.dir, "-o", os.path.join(self.top, "out"), "--fast")
        self.assertEqual(r.returncode, 0, r.stderr)

    @both
    def test_a_subtitle_that_ends_before_it_starts_is_named(self):
        good = "00:00:00,500 --> 00:00:01,000\nShown\n"
        for name, text in (("a.srt", "1\n00:00:01,500 --> 00:00:00,500\nLost\n\n2\n" + good),
                           ("a.vtt", "WEBVTT\n\n00:01.500 --> 00:00.500\nLost\n\n" + good.replace(",", ".")),
                           ("a.ass", "[Events]\nFormat: Layer, Start, End, Text\nDialogue: 0,0:00:01.50,0:00:00.50,Lost\n"
                                     "Dialogue: 0,0:00:00.50,0:00:01.00,Shown\n")):
            with open(os.path.join(self.dir, "media", name), "w", encoding="utf-8") as f:
                f.write(text)
            self.put(dict(self.read(), titles=[dict(self.read()["titles"][0], subtitles=[{"file": f"media/{name}", "lang": "en"}])]))
            r = self.run_("validate", self.dir)
            self.assertIn("titles[0].subtitles[0]: 1 cue(s) end before or as they start (the first at 0:00:01.500) and will not show",
                          r.stdout + r.stderr, name)

    # -- one bad project among others, and what a command says
    @both
    def test_a_queue_goes_on_after_an_error_of_the_disk(self):
        good = os.path.join(self.top, "good")
        shutil.copytree(self.dir, good)
        with open(os.path.join(self.dir, "output"), "w", encoding="utf-8") as f:
            f.write("a file named as the folder")
        r = self.run_("queue", self.dir, good, "--fast", "--json")
        done = next(e for e in map(json.loads, r.stdout.splitlines()) if e.get("event") == "result")
        self.assertEqual([b["ok"] for b in done["builds"]], [False, True], r.stderr)
        self.assertIn("is a file, not a folder", done["builds"][0]["error"])

    @both
    def test_what_is_to_be_typed_next_can_be_typed(self):
        name = "it's a disc"
        for command in ("init", "testdisc"):
            r = self.run_(command, os.path.join(self.top, command, name), "--force")
            self.assertEqual(r.returncode, 0, r.stderr)
            line = next(x for x in r.stdout.splitlines() if "oncemore iso" in x)
            said = subprocess.run(["sh", "-c", line.replace("oncemore iso", "printf '%s\\n'")], capture_output=True, text=True).stdout
            self.assertEqual(said.splitlines(), [os.path.join(self.top, command, name, "project.oncemore.json"), "-o", name + ".iso"])

    @both
    def test_a_cache_that_is_not_there(self):
        for args in (("clean", self.dir), ("cache", self.dir, "--clear")):
            r = self.run_(*args)
            self.assertEqual((r.returncode, "There is no cache at" in r.stdout), (0, True), r.stdout)

    @both
    def test_a_row_with_a_name_that_is_too_long(self):
        rows = os.path.join(self.top, "rows.csv")
        with open(rows, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows([["name"], ["a" * 250]])
        self.refused("the name is too long (250 letters; at most 100)", "batch", self.dir, rows, "-o", os.path.join(self.top, "out"))

    @both
    def test_a_key_that_does_nothing_is_said(self):
        self.put(dict(self.read(), menus=[{"id": "m", "buttons": [{"id": "play", "label": "Play", "x": 100, "y": 200, "action": "title:t1"}]}],
                      disc=dict(self.read()["disc"], first_play="menu:m")))
        self.refused("select:zz: no such button here (none)", "simulate", self.dir, "--keys", "enter,select:zz")
        r = self.run_("simulate", self.dir, "--keys", "99,enter,99")
        self.assertEqual(r.stdout.count("(no button 99 here)"), 2, r.stdout)


if __name__ == "__main__":
    unittest.main()
