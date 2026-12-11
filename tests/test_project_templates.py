"""Project templates (DECISIONS §184): File > Save project as template keeps a
project's structure (disc settings, menus with copies of their files, titles
as slots) without its recordings, chapters or menus of names; File > New
makes a project from one with its titles as empty slots, which validation
names; Import from template brings its menus, disc settings or title
settings into an open project."""

import io
import json
import os
import shutil
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

from oncemore import projecttemplates as PT
from oncemore import silencechapters as sc
from oncemore.cli import main as cli
from oncemore.errors import ProjectError
from oncemore.project import PROJECT_FILENAME, build_project

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

NAMES = ["Hana", "Sora", "Riku", "Mei"]


def write(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def recital(folder, font_outside=None):
    """The yearly recital disc: a making-of video plays first, then the top
    menu; the show returns to the top menu; a thumbnail chapter menu, 8 a
    page, 30 s in; a menu of names; theme colours and a font."""
    for name, data in (("making.mp4", b"making-of"), ("show.mp4", b"the recording"),
                       ("top.png", b"top background"), ("music.wav", b"top music"),
                       ("chbg.png", b"chapter menu background"), ("chmusic.wav", b"ch music"),
                       ("show.srt", b"1\n00:00:01,000 --> 00:00:02,000\nhi\n"),
                       ):
        write(os.path.join(folder, "media", name), data)
    from oncemore.menu import find_font
    shutil.copy(find_font(None, "Ag" + "".join(NAMES)), os.path.join(folder, "media", "font.ttf"))
    data = {
        "version": 1,
        "disc": {"label": "RECITAL", "standard": "NTSC", "aspect": "16:9", "target": "DVD5",
                 "first_play": "title:making", "thumbnail_offset": 30,
                 "theme": {"highlight_color": "#FFCC00", "background_color": "#102030"},
                 "rom_files": ["media/show.srt"], "layer_break": "auto"},
        "titles": [
            {"id": "making", "name": "Making of", "source": "media/making.mp4",
             "end_action": "menu:top", "chapters": [0, 30]},
            {"id": "show", "name": "Recital 2026", "source": "media/show.mp4",
             "audio": {"codec": "ac3", "bitrate": "256k"},
             "end_action": "menu:top", "remote_menu": "top",
             "subtitles": [{"file": "media/show.srt", "lang": "ja"}],
             "auto_chapter_menu": {"id": "scenes", "back": "menu:top", "chapters_per_page": 8,
                                   "thumbnail_offset": 30, "background": "media/chbg.png",
                                   "audio": "media/chmusic.wav"}},
        ],
        "menus": [{"id": "top", "background": "media/top.png", "audio": "media/music.wav",
                   "buttons": [{"id": "play", "label": "PLAY", "x": 80, "y": 200,
                                "action": "title:show"},
                               {"id": "scenes", "label": "SCENES", "x": 80, "y": 260,
                                "action": "menu:scenes"},
                               {"id": "prog", "label": "PROGRAM", "x": 80, "y": 320,
                                "action": "menu:program"},
                               {"id": "making", "label": "MAKING OF", "x": 80, "y": 380,
                                "action": "title:making"}]}],
    }
    sc.apply(data, "show", {"chapters": [0.0, 60.0, 120.0, 180.0], "names": NAMES})
    data["disc"]["font"] = font_outside or "media/font.ttf"
    with open(os.path.join(folder, PROJECT_FILENAME), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return data


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-ptpl-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.lib = os.path.join(self.tmp, "library")
        env = mock.patch.dict(os.environ, {"ONCEMORE_TEMPLATES": self.lib})
        env.start()
        self.addCleanup(env.stop)
        self.a = os.path.join(self.tmp, "a")
        self.data = recital(self.a)

    def read(self, *parts):
        with open(os.path.join(*parts), encoding="utf-8") as f:
            return json.load(f)


class TestSave(Base):
    def test_save_keeps_the_structure_not_the_recordings(self):
        names = [m["id"] for m in self.data["menus"] if sc.names_of(m, "show")]
        self.assertTrue(names)                                  # (the list made one)
        tid = PT.save(self.data, "Recital", self.a)
        self.assertEqual(tid, "recital")
        folder = os.path.join(self.lib, "projects", tid)
        saved = self.read(folder, PROJECT_FILENAME)
        man = self.read(folder, "manifest.json")
        self.assertEqual(man["name"], "Recital")
        self.assertEqual(man["titles"], [{"id": "making", "name": "Making of"},
                                         {"id": "show", "name": "Recital 2026"}])
        self.assertIn("created", man)
        self.assertIn("oncemore", man)
        # titles: slots with their settings, nothing of the recording
        making, show = saved["titles"]
        for t in (making, show):
            for k in ("source", "chapters", "subtitles", "clips", "slideshow"):
                self.assertNotIn(k, t)
        self.assertEqual(show["audio"], {"codec": "ac3", "bitrate": "256k"})
        self.assertEqual(show["end_action"], "menu:top")       # (set by hand: kept)
        self.assertEqual(show["remote_menu"], "top")
        self.assertEqual(show["auto_chapter_menu"]["chapters_per_page"], 8)
        self.assertEqual(show["auto_chapter_menu"]["thumbnail_offset"], 30)
        # the disc: kept but the files of one year's recording
        disc = saved["disc"]
        self.assertEqual(disc["label"], "RECITAL")
        self.assertEqual(disc["first_play"], "title:making")
        self.assertEqual(disc["theme"]["highlight_color"], "#FFCC00")
        self.assertEqual(disc["thumbnail_offset"], 30)
        self.assertNotIn("rom_files", disc)
        self.assertNotIn("layer_break", disc)
        # the menus of names are left out; the link to them becomes stop
        self.assertEqual([m["id"] for m in saved["menus"]], ["top"])
        top = saved["menus"][0]
        self.assertEqual([b["action"] for b in top["buttons"]],
                         ["title:show", "menu:scenes", "stop", "title:making"])
        # files: the menus', the chapter menu's and the font, never a recording
        self.assertEqual(sorted(man["files"]), ["media/chbg.png", "media/chmusic.wav",
                                                "media/font.ttf", "media/music.wav",
                                                "media/top.png"])
        stored = sorted(os.path.relpath(os.path.join(r, f), os.path.join(folder, "assets"))
                        for r, _, fs in os.walk(os.path.join(folder, "assets")) for f in fs)
        self.assertEqual(stored, sorted(man["files"]))
        self.assertNotIn("show.mp4", json.dumps(saved))
        self.assertNotIn("making.mp4", json.dumps(saved))
        self.assertEqual(PT.save(self.data, "Recital", self.a), "recital_2")   # no overwrite

    def test_links_to_names_menus_go_to_their_default(self):
        d = json.loads(json.dumps(self.data))
        d["disc"]["first_play"] = "menu:program"
        d["titles"][0]["end_action"] = "menu:program"
        d["menus"][0]["end_action"] = "menu:program"
        d["menus"][0]["loop"] = True
        d["playlists"] = [{"id": "pl", "items": ["making"], "end_action": "menu:program"}]
        d["scripts"] = {"go": "jump menu:program"}
        s = PT.structure(d)
        self.assertNotIn("first_play", s["disc"])
        self.assertNotIn("end_action", s["titles"][0])
        self.assertNotIn("end_action", s["menus"][0])
        self.assertNotIn("end_action", s["playlists"][0])
        self.assertEqual(s["playlists"][0]["items"], ["making"])       # (its structure)
        self.assertEqual(s["scripts"]["go"], "jump menu:top")
        # (what the list itself set: the show's end action, which was the menu of names)
        d2 = json.loads(json.dumps(self.data))
        del d2["titles"][1]["end_action"]
        del d2["disc"]["font"]
        sc.apply(d2, "show", {"chapters": [0.0, 60.0], "names": NAMES[:2]})
        self.assertEqual(d2["titles"][1]["end_action"], "menu:program")
        self.assertNotIn("end_action", PT.structure(d2)["titles"][1])

    def test_outside_font_carried(self):
        outside = os.path.join(self.tmp, "fonts", "Rounded.ttf")
        os.makedirs(os.path.dirname(outside))
        shutil.copy(os.path.join(self.a, "media", "font.ttf"), outside)
        data = recital(os.path.join(self.tmp, "b"), font_outside=outside)
        data["disc"]["subtitle_style"] = {"size": 30, "font": outside}
        tid = PT.save(data, "With font", os.path.join(self.tmp, "b"))
        saved = self.read(self.lib, "projects", tid, PROJECT_FILENAME)
        self.assertEqual(saved["disc"]["font"], "media/Rounded.ttf")
        self.assertEqual(saved["disc"]["subtitle_style"]["font"], "media/Rounded.ttf")
        self.assertTrue(os.path.isfile(os.path.join(self.lib, "projects", tid, "assets",
                                                    "media", "Rounded.ttf")))
        # on another computer: the original font and media gone, the template builds
        shutil.rmtree(os.path.join(self.tmp, "fonts"))
        shutil.rmtree(os.path.join(self.tmp, "b", "media"))
        n = os.path.join(self.tmp, "n")
        PT.new(tid, n)
        new = self.read(n, PROJECT_FILENAME)
        for t, f in zip(new["titles"], ("m.mp4", "s.mp4")):
            write(os.path.join(n, "media", f))
            t["source"] = "media/" + f
        self.assertTrue(os.path.isfile(os.path.join(n, new["disc"]["subtitle_style"].pop("font"))))
        # (subtitle_style.font is another change's key: carried here, checked there)
        p = build_project(new, os.path.join(n, PROJECT_FILENAME), check_files=True)
        self.assertEqual(p.disc.font, os.path.join(n, "media", "Rounded.ttf"))
        self.assertTrue(os.path.isfile(os.path.join(n, "media", "chmusic.wav")))

    def test_list_rename_delete(self):
        tid = PT.save(self.data, "Recital", self.a)
        self.assertEqual([x["name"] for x in PT.list_templates()], ["Recital"])
        PT.rename(tid, "Recital (every year)")
        self.assertEqual(PT.list_templates()[0]["name"], "Recital (every year)")
        with self.assertRaises(ValueError):
            PT.rename(tid, " ")
        with self.assertRaises(ValueError):
            PT.delete("../a")
        PT.delete(tid)
        self.assertEqual(PT.list_templates(), [])
        with self.assertRaises(FileNotFoundError):
            PT.delete(tid)

    def test_menu_templates_never_see_or_delete_the_project_folder(self):
        from oncemore import usertemplates
        PT.save(self.data, "Recital", self.a)
        self.assertEqual(usertemplates.list_templates(), [])
        with self.assertRaises(ValueError):
            usertemplates.delete("projects")
        self.assertTrue(os.path.isdir(os.path.join(self.lib, "projects", "recital")))


class TestNew(Base):
    def test_new_project_has_slots_then_validates(self):
        tid = PT.save(self.data, "Recital", self.a)
        shutil.rmtree(os.path.join(self.a, "media"))              # the originals gone
        b = os.path.join(self.tmp, "next year")
        res = PT.new(tid, b)
        self.assertEqual(res["slots"], ["making", "show"])
        path = os.path.join(b, PROJECT_FILENAME)
        for f in ("top.png", "music.wav", "font.ttf", "chbg.png", "chmusic.wav"):
            self.assertTrue(os.path.isfile(os.path.join(b, "media", f)), f)
        self.assertFalse(os.path.exists(os.path.join(b, "media", "show.mp4")))
        data = self.read(path)
        # before the recordings: a clear message for each slot, no crash
        with self.assertRaises(ProjectError) as cm:
            build_project(data, path, check_files=True)
        msgs = [i["message"] for i in cm.exception.issues]
        self.assertIn("title 'show' has no recording yet: add its video", msgs)
        self.assertIn("title 'making' has no recording yet: add its video", msgs)
        self.assertEqual(cm.exception.issues[0]["path"], "titles[0].source")
        # (the previews, which do not check files, only warn)
        p = build_project(data, path, check_files=False)
        self.assertIn("title 'show' has no recording yet: add its video", p.warnings)
        # with this year's recordings: valid, with the old settings
        write(os.path.join(b, "media", "making 2027.mp4"))
        write(os.path.join(b, "media", "show 2027.mp4"))
        data["titles"][0]["source"] = "media/making 2027.mp4"
        data["titles"][1]["source"] = "media/show 2027.mp4"
        p = build_project(data, path, check_files=True)
        self.assertEqual(p.disc.first_play, "title:making")
        self.assertEqual(p.title("making").end_action, "menu:top")
        self.assertEqual(p.title("show").end_action, "menu:top")
        self.assertEqual(p.disc.thumbnail_offset, 30)
        self.assertEqual(p.disc.font, os.path.join(b, "media", "font.ttf"))
        self.assertIsNotNone(p.menu("scenes"))
        self.assertEqual(p.menu("top").audio, os.path.join(b, "media", "music.wav"))
        # and the list of names made again, this year's
        here = os.getcwd()
        os.chdir(b)                         # (the font as the project names it)
        try:
            sc.apply(data, "show", {"chapters": [0.0, 50.0, 100.0], "names": ["Aoi", "Ren", "Yui"]})
        finally:
            os.chdir(here)
        build_project(data, path, check_files=True)

    def test_new_refuses_a_folder_with_a_project(self):
        tid = PT.save(self.data, "Recital", self.a)
        from oncemore.errors import OncemoreError
        with self.assertRaises(OncemoreError):
            PT.new(tid, self.a)
        with self.assertRaises(FileNotFoundError):
            PT.new("nothing", os.path.join(self.tmp, "x"))

    def test_more_than_one_of_source_slideshow_clips_still_said(self):
        d = {"version": 1, "disc": {"label": "X", "standard": "NTSC", "aspect": "16:9"},
             "titles": [{"id": "t", "source": "a.mp4", "clips": [{"source": "a.mp4"}]}]}
        with self.assertRaises(ProjectError) as cm:
            build_project(d, os.path.join(self.tmp, "p.json"), check_files=False)
        self.assertIn("give one of source, slideshow or clips",
                      [i["message"] for i in cm.exception.issues])


class TestImport(Base):
    def other(self):
        """This year's project, made by hand: its own top menu, a title show."""
        c = os.path.join(self.tmp, "c")
        write(os.path.join(c, "media", "show.mp4"), b"this year")
        write(os.path.join(c, "media", "show.srt"), b"1\n00:00:01,000 --> 00:00:02,000\nhi\n")
        write(os.path.join(c, "media", "top.png"), b"another picture")    # same name
        data = {"version": 1,
                "disc": {"label": "MINE", "standard": "NTSC", "aspect": "16:9"},
                "titles": [{"id": "show", "source": "media/show.mp4",
                            "chapters": [0, 10, 20],
                            "subtitles": [{"file": "media/show.srt"}]}],
                "menus": [{"id": "top", "buttons": [{"id": "p", "label": "P", "x": 1, "y": 1,
                                                    "action": "title:show"}]}]}
        sc.apply(data, "show", {"chapters": [0.0, 10.0, 20.0], "names": ["A", "B", "C"]})
        return c, data

    def test_menus_only_by_default_renamed_and_relinked(self):
        tid = PT.save(self.data, "Recital", self.a)
        c, data = self.other()
        before = json.loads(json.dumps(data))
        out, rep = PT.import_parts(tid, data, c, write=False)
        self.assertEqual(rep["menus"], ["top-2"])
        self.assertEqual(rep["renamed"], {"top": "top-2"})
        self.assertFalse(os.path.exists(os.path.join(c, "media", "top_2.png")))  # (not yet)
        out, rep = PT.import_parts(tid, data, c)
        self.assertEqual(data, before)                          # (a new dict)
        new = out["menus"][-1]
        self.assertEqual(new["id"], "top-2")
        self.assertEqual(new["background"], "media/top_2.png")  # beside the project's own
        with open(os.path.join(c, "media", "top_2.png"), "rb") as f:
            self.assertEqual(f.read(), b"top background")
        with open(os.path.join(c, "media", "top.png"), "rb") as f:
            self.assertEqual(f.read(), b"another picture")
        self.assertEqual(new["audio"], "media/music.wav")
        # links: to titles it has, kept; to menus it has not, stop
        self.assertEqual([b["action"] for b in new["buttons"]],
                         ["title:show", "stop", "stop", "stop"])
        # the project's own: untouched (menus, names, chapters, subtitles, disc)
        self.assertEqual(out["menus"][:-1], before["menus"])
        self.assertEqual(out["titles"], before["titles"])
        self.assertEqual(out["disc"], before["disc"])
        build_project(out, os.path.join(c, PROJECT_FILENAME), check_files=False)

    def test_disc_and_titles(self):
        tid = PT.save(self.data, "Recital", self.a)
        c, data = self.other()
        out, rep = PT.import_parts(tid, data, c, menus=True, disc=True, titles=True)
        show = out["titles"][0]
        self.assertEqual(show["chapters"], data["titles"][0]["chapters"])   # never changed
        self.assertEqual(show["subtitles"], data["titles"][0]["subtitles"])
        self.assertEqual(show["auto_chapter_menu"]["chapters_per_page"], 8)
        self.assertEqual(show["auto_chapter_menu"]["background"], "media/chbg.png")
        self.assertEqual(show["remote_menu"], "top-2")                      # renamed with it
        self.assertEqual(show["end_action"], "menu:top-2")
        self.assertEqual(out["disc"]["thumbnail_offset"], 30)
        self.assertEqual(out["disc"]["theme"]["highlight_color"], "#FFCC00")
        self.assertEqual(out["disc"]["font"], "media/font.ttf")
        self.assertEqual(out["disc"]["label"], "MINE")
        self.assertTrue(os.path.isfile(os.path.join(c, "media", "font.ttf")))
        # the template's first play (its making-of) is a title this project lacks
        self.assertNotEqual(out["disc"].get("first_play"), "title:making")
        self.assertIn({"disc": "first_play", "value": "title:making",
                       "why": "the project has no such link"}, rep["skipped"])
        new = next(m for m in out["menus"] if m["id"] == "top-2")
        self.assertEqual(new["buttons"][1]["action"], "menu:scenes")       # its chapter menu now
        build_project(out, os.path.join(c, PROJECT_FILENAME), check_files=True)


class TestCli(Base):
    def run_cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli(list(args) + ["--json"])
        lines = [json.loads(x) for x in buf.getvalue().splitlines() if x.strip()]
        return code, lines[-1]

    def test_save_list_new_rename_import_delete(self):
        code, r = self.run_cli("template", "save", self.a, "Recital")
        self.assertEqual((code, r["id"]), (0, "recital"), r)
        code, r = self.run_cli("template", "list")
        self.assertEqual([x["id"] for x in r["templates"]], ["recital"])
        self.assertEqual([t["id"] for t in r["templates"][0]["titles"]], ["making", "show"])
        b = os.path.join(self.tmp, "b")
        code, r = self.run_cli("template", "new", "recital", b)
        self.assertEqual((code, r["slots"]), (0, ["making", "show"]), r)
        code, r = self.run_cli("validate", b, "--no-media")
        self.assertEqual(code, 0, r)
        code, r = self.run_cli("validate", b)
        self.assertNotEqual(code, 0)
        self.assertIn("title 'making' has no recording yet: add its video",
                      [i["message"] for i in r["issues"]])
        code, r = self.run_cli("template", "rename", "recital", "Every year")
        self.assertEqual(code, 0, r)
        self.assertEqual(self.run_cli("template", "list")[1]["templates"][0]["name"], "Every year")
        code, r = self.run_cli("template", "import", self.a, "recital", "--disc")
        self.assertEqual(code, 0, r)
        self.assertEqual(r["menus"], [])
        self.assertIn("theme", r["disc"])
        code, r = self.run_cli("template", "import", self.a, "recital")
        self.assertEqual((code, r["menus"]), (0, ["top-2"]), r)
        self.assertIn("top-2", [m["id"] for m in self.read(self.a, PROJECT_FILENAME)["menus"]])
        code, r = self.run_cli("template", "delete", "recital")
        self.assertEqual(code, 0, r)
        code, r = self.run_cli("template", "delete", "recital")
        self.assertNotEqual(code, 0)
        self.assertIn("no project template", r["message"] if "message" in r else json.dumps(r))


class TestServer(Base):
    def setUp(self):
        super().setUp()
        self.s = GuiServer(self.a)
        self.addCleanup(self.s.close)

    def test_endpoints(self):
        code, r = self.s.call("/api/save_project_template", "POST",
                              {"name": "Recital", "project": self.data})
        self.assertEqual((code, r["id"]), (200, "recital"), r)
        code, r = self.s.call("/api/project_templates")
        self.assertEqual([x["name"] for x in r["templates"]], ["Recital"])
        self.assertEqual(r["folder"], os.path.join(self.lib, "projects"))
        code, r = self.s.call("/api/rename_project_template", "POST",
                              {"template": "recital", "name": "Yearly"})
        self.assertEqual((code, r["templates"][0]["name"]), (200, "Yearly"), r)
        # Import from template: first what it would do, then done
        code, r = self.s.call("/api/import_template", "POST",
                              {"template": "recital", "project": self.data, "menus": True})
        self.assertEqual(code, 200, r)
        self.assertEqual(r["report"]["renamed"], {"top": "top-2"})
        self.assertFalse(os.path.exists(os.path.join(self.a, "media", "top_2.png")))
        code, r = self.s.call("/api/import_template", "POST",
                              {"template": "recital", "project": self.data, "menus": True,
                               "write": True})
        self.assertEqual(code, 200, r)
        self.assertIn("top-2", [m["id"] for m in r["project"]["menus"]])
        # File > New from it, in another folder
        b = os.path.join(self.tmp, "b")
        code, r = self.s.call("/api/switch", "POST", {"path": b, "create": True})
        self.assertEqual(code, 200, r)
        code, r = self.s.call("/api/new", "POST", {"template": "recital", "label": "秋の発表会"})
        self.assertEqual(code, 200, r)
        # the name typed in the dialog, not the template's
        self.assertEqual(r["project"]["disc"]["label"], "秋の発表会")
        self.assertEqual([t.get("source") for t in r["project"]["titles"]], [None, None])
        self.assertFalse(r["check"]["valid"])
        self.assertIn("title 'show' has no recording yet: add its video",
                      [i["message"] for i in r["check"]["issues"]])
        # building with an empty slot is refused with that message
        code, r = self.s.call("/api/validate", "POST", {})
        self.assertEqual(code, 422, r)
        self.assertIn("title 'making' has no recording yet: add its video",
                      [i["message"] for i in r["issues"]])
        code, r = self.s.call("/api/build", "POST", {"kind": "folder"})
        self.assertEqual(code, 200, r)
        for _ in range(200):
            j = self.s.call(f"/api/jobs/{r['job']}")[1]
            if j["done"]:
                break
            time.sleep(0.05)
        self.assertFalse(j["ok"])
        err = [e for e in j["events"] if e.get("event") == "error"][0]
        self.assertIn("title 'making' has no recording yet: add its video",
                      [i["message"] for i in err["issues"]])
        self.assertFalse(os.path.exists(os.path.join(b, "output")))
        # the navigation preview still works on slots
        code, r = self.s.call("/api/graph", "POST", {"project": self.s.call("/api/state")[1]["project"]})
        self.assertEqual(code, 200, r)
        code, r = self.s.call("/api/delete_project_template", "POST", {"template": "recital"})
        self.assertEqual((code, r["templates"]), (200, []), r)
        self.assertEqual(self.s.call("/api/delete_project_template", "POST",
                                     {"template": "recital"})[0], 404)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestProjectTemplatesApp(Base):
    def test_save_new_from_template_and_the_empty_slot(self):
        from .test_gui import TestGuiBrowser
        s = GuiServer(self.a)
        self.addCleanup(s.close)
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("dialog", lambda d: d.accept())
            page.goto(f"{s.base}/#token={s.app.token}")
            page.locator(".nav-item").first.wait_for(timeout=120000)
            # File > Save project as template…
            page.click("#menubar > button:has-text('File')")
            page.click(".popup.from-bar button:has-text('Save project as template')")
            page.fill("#ptpl-name", "Recital")
            page.click("#ptpl-ok")
            page.wait_for_selector("text=Saved “Recital”")
            self.assertEqual([x["name"] for x in PT.list_templates()], ["Recital"])
            page.keyboard.press("Escape")
            # the Library lists it, with rename and delete
            page.evaluate("window.oncemoreCommand('win_library')")
            page.wait_for_selector("[data-ptpl-del='recital']")
            # File > New project… in a new folder, then From template
            page.evaluate("window.oncemoreCommand('new_project')")
            page.fill("#fb-path", self.tmp)
            page.press("#fb-path", "Enter")
            page.fill("#fb-name", "next")
            page.click("#fb-ok")
            page.wait_for_selector("#np-template")
            page.select_option("#np-template", "recital")
            page.click("#np-from-template")
            page.click(".nav-item[data-view=title][data-id=show]", timeout=60000)
            # the empty slot: said in the monitor and in the inspector
            slot = page.locator(".empty-slot")
            slot.wait_for()
            self.assertIn("No recording yet", slot.inner_text())
            self.assertEqual(page.input_value("#inspector select[data-k=source]"), "__none__")
            self.assertIn("No recording yet", page.locator("#inspector").inner_text())
            self.assertIn("No recording", page.locator(".nav-item[data-view=title][data-id=show]").inner_text())
            # a recording chosen into it
            clip = os.path.join(self.tmp, "show 2027.mp4")
            write(clip, b"this year's recording")
            with page.expect_file_chooser() as fc:
                page.click("#slot-choose")
            fc.value.set_files(clip)
            path = os.path.join(self.tmp, "next", PROJECT_FILENAME)
            for _ in range(100):
                show = next(t for t in self.read(path)["titles"] if t["id"] == "show")
                if show.get("source"):
                    break
                page.wait_for_timeout(100)
            self.assertEqual(show.get("source"), "media/show 2027.mp4")
            page.wait_for_selector(".empty-slot", state="detached")
            # File > Import from template: what it adds and renames, before OK; one undo step
            page.click("#menubar > button:has-text('File')")
            page.click(".popup.from-bar button:has-text('Import from template')")
            page.wait_for_selector("#imp-what .imp-renamed")
            self.assertIn("“top” is added as “top-2”", page.inner_text("#imp-what"))
            page.click("#imp-ok")
            ids = lambda: [m["id"] for m in self.read(path)["menus"]]      # noqa: E731
            for _ in range(100):
                if "top-2" in ids():
                    break
                page.wait_for_timeout(100)
            self.assertEqual(ids(), ["top", "top-2"])
            page.evaluate("window.oncemoreCommand('undo')")
            for _ in range(100):
                if "top-2" not in ids():
                    break
                page.wait_for_timeout(100)
            self.assertEqual(ids(), ["top"])
            self.assertEqual(errors, [])
            browser.close()


class TestMcp(Base):
    def test_list_and_import(self):
        from oncemore import mcp
        from .test_mcp import MODERN
        PT.save(self.data, "Recital", self.a)
        server = mcp.Server([self.tmp])

        def call(name, **args):
            r = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                               "params": {"name": name, "arguments": args, "_meta": MODERN}})
            return r["result"]
        r = call("project_templates")
        self.assertFalse(r.get("isError"), r)
        self.assertEqual([x["id"] for x in r["structuredContent"]["templates"]], ["recital"])
        r = call("import_from_template", folder=self.a, template="recital")
        self.assertFalse(r.get("isError"), r)
        self.assertEqual(r["structuredContent"]["renamed"], {"top": "top-2"})
        self.assertIn("top-2", [m["id"] for m in self.read(self.a, PROJECT_FILENAME)["menus"]])
