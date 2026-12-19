"""Editing a show in the app (DECISIONS §205): a title kept from `in` to
`out` of its recording, several files joined into one title, and copy and
paste of menus, titles and menu objects between projects.

The trim is measured in what ffmpeg makes from a synthetic recording (a
flash and a beep 2 s in); paste is checked on two project folders, through
the module and the server; the app's side with Playwright."""

import json
import os
import shutil
import tempfile
import unittest

from oncemore import clipboard, clips, encode
from oncemore import build as B
from oncemore.errors import OncemoreError, ProjectError
from oncemore.project import build_project
from oncemore.scaffold import sample_project

from . import pagekeys
from .helpers import have
from .test_gui import GuiServer
from .test_media_basics import ff, onsets

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


def virtual(title):
    data = sample_project()
    data["titles"][1] = dict({"id": "t2", "source": "media/sample_b.mp4"}, **title)
    return build_project(data, "/virtual/project.oncemore.json", check_files=False)


def issues(title):
    with self_raises() as cm:
        virtual(title)
    return cm.exception.issues


class self_raises:
    def __enter__(self):
        return self

    def __exit__(self, kind, exc, tb):
        if kind is None:
            raise AssertionError("no ProjectError")
        if not issubclass(kind, ProjectError):
            return False
        self.exception = exc
        return True


class TestTrimProject(unittest.TestCase):
    def test_kept_part_is_one_clip(self):
        p = virtual({"in": "00:00:05", "out": 20,
                     "chapters": [0, {"time": 3, "name": "Song 1", "poster": 7}, 6,
                                  {"time": 12, "name": "Song 2"}, 25]})
        t = p.title("t2")
        self.assertEqual([(c.source, c.start, c.end) for c in t.clips],
                         [("/virtual/media/sample_b.mp4", 5.0, 20.0)])
        # the chapter playing at `in` starts the kept part, with its name
        self.assertEqual(t.chapters, [0.0, 1.0, 7.0])
        self.assertEqual(t.chapter_names, ["Song 1", None, "Song 2"])
        self.assertEqual(t.chapter_posters, [2.0, None, None])
        self.assertFalse(t.clip_chapters)
        warned = [w for w in p.warnings if "titles[1].chapters" in w]
        self.assertEqual(len(warned), 1)
        self.assertIn("1 chapter(s) outside the kept part", warned[0])
        self.assertIn("0:00:25.000", warned[0])

    def test_without_chapters_and_out(self):
        t = virtual({"in": 4}).title("t2")
        self.assertEqual([(c.start, c.end) for c in t.clips], [(4.0, None)])
        self.assertEqual(t.chapters, [0.0])

    def test_buttons_subtitles_captions_follow(self):
        p = virtual({"in": 10, "out": 30,
                     "buttons": [{"id": "a", "start": 12, "end": 20, "x": 10, "y": 10,
                                  "width": 40, "height": 40, "action": "stop"},
                                 {"id": "b", "start": 2, "end": 5, "x": 10, "y": 10,
                                  "width": 40, "height": 40, "action": "stop"},
                                 {"id": "c", "start": 25, "x": 10, "y": 10,
                                  "width": 40, "height": 40, "action": "stop"}]})
        t = p.title("t2")
        self.assertEqual([(b.id, b.start, b.end) for b in t.buttons],
                         [("a", 2.0, 10.0), ("c", 15.0, None)])
        self.assertTrue(any("'b' is outside the kept part" in w for w in p.warnings))
        t = virtual({"in": 10, "subtitles": [{"file": "media/a.srt", "offset": 1}]}).title("t2")
        self.assertEqual(t.subtitles[0].offset, 11.0)

    def test_refused(self):
        for extra, key in (({"audio_tracks": [{}]}, "audio_tracks"),
                           ({"angles": ["media/b.mp4"]}, "angles"),
                           ({"transcode": False}, "transcode"),
                           ({"audio": {"passthrough": True}}, "audio.passthrough")):
            with self.subTest(key=key):
                found = issues(dict({"in": 1}, **extra))
                self.assertIn(("trim_not_with", f"titles[1].{key}"),
                              [(i.get("code"), i["path"]) for i in found])
        self.assertIn("out_before_in", [i.get("code") for i in issues({"in": 9, "out": 3})])

    def test_untrimmed_title_unchanged(self):
        t = virtual({"chapters": [0, 6]}).title("t2")
        self.assertEqual(t.clips, [])
        self.assertEqual(t.chapters, [0.0, 6.0])
        self.assertEqual(t.source, "/virtual/media/sample_b.mp4")

    def test_schema_takes_it(self):
        from oncemore import schemalite
        here = os.path.dirname(__file__)
        for path in ("schema/project.schema.json", "oncemore/project.schema.json"):
            with open(os.path.join(here, "..", path), encoding="utf-8") as f:
                props = json.load(f)["$defs"]["title"]["properties"]
            self.assertIn("in", props)
            self.assertIn("out", props)
        self.assertTrue(schemalite)


class TestJoinCheck(unittest.TestCase):
    PROBES = {"a.mp4": {"has_video": True, "width": 1920, "height": 1080, "fps": 29.97,
                        "audio_streams": 1},
              "b.mp4": {"has_video": True, "width": 1920, "height": 1080, "fps": "30000/1001",
                        "audio_streams": 1},
              "c.mov": {"has_video": True, "width": 1280, "height": 720, "fps": 25.0,
                        "audio_streams": 0},
              "d.wav": {"has_video": False, "has_audio": True, "audio_streams": 1}}

    def test_order_and_notes(self):
        r = clips.join_check(["b.mp4", "a.mp4", "c.mov"], self.PROBES.get)
        self.assertEqual(r["clips"], [{"source": "b.mp4"}, {"source": "a.mp4"},
                                      {"source": "c.mov"}])
        self.assertEqual([(n["code"], n["file"]) for n in r["notes"]],
                         [("join_converted", "c.mov"), ("join_silent", "c.mov")])
        self.assertEqual(r["notes"][0]["to_size"], "1920x1080")
        self.assertTrue(r["ok"])
        r = clips.join_check(["a.mp4", "d.wav"], self.PROBES.get)
        self.assertFalse(r["ok"])
        with self.assertRaises(ValueError):
            clips.join_check(["a.mp4"], self.PROBES.get)


class Media(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not have("ffmpeg", "ffprobe"):
            raise unittest.SkipTest("needs ffmpeg")
        cls.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-edit-"))
        m = os.path.join(cls.dir, "media")
        os.makedirs(m)
        ff("-f", "lavfi", "-i", "color=black:s=320x180:r=25:d=5", "-f", "lavfi",
           "-i", "sine=f=1000:r=48000:d=5", "-filter_complex",
           "[0:v]geq=lum='if(gte(T,2),235,16)':cb=128:cr=128[v];"
           "[1:a]volume='if(gte(t,2),0.5,0)':eval=frame[a]", "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", f"{m}/flash.mp4")
        ff("-f", "lavfi", "-i", "color=blue:s=640x360:r=30:d=2", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", f"{m}/other.mp4")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)


class TestTrimEncoded(Media):
    def test_only_the_kept_part(self):
        d = {"version": 1, "disc": {"label": "T", "standard": "PAL", "aspect": "16:9"},
             "titles": [{"id": "t1", "source": "media/flash.mp4", "in": 0.5, "out": 4.5,
                         "chapters": [0, 3]}]}
        p = build_project(d, os.path.join(self.dir, "project.oncemore.json"))
        t = p.titles[0]
        info = B.inspect(p)[0]["t1"]
        self.assertAlmostEqual(info["duration"], 4.0, delta=0.05)
        self.assertEqual(t.chapters, [0.0, 2.5])
        w = tempfile.mkdtemp(prefix="w-", dir=self.dir)
        out = os.path.join(w, "t.mpg")
        encode.encode_title(t, info, p.disc, 4_000_000, out, w, two_pass=False)
        flash, beep = onsets(out)
        self.assertAlmostEqual(flash, 1.5, delta=0.08)       # 2 s in the recording
        self.assertAlmostEqual(beep, 1.5, delta=0.08)
        self.assertAlmostEqual(encode.probe(out)["duration"], 4.0, delta=0.15)


class TestJoinServer(Media):
    def test_api(self):
        g = GuiServer(self.dir)
        try:
            code, r = g.call("/api/join", "POST", {"paths": ["media/flash.mp4", "media/other.mp4"]})
            self.assertEqual(code, 200, r)
            self.assertEqual([c["source"] for c in r["clips"]],
                             ["media/flash.mp4", "media/other.mp4"])
            self.assertEqual([(n["code"], n["file"]) for n in r["notes"]],
                             [("join_converted", "media/other.mp4"),
                              ("join_silent", "media/other.mp4")])
            code, r = g.call("/api/join", "POST", {"paths": ["media/flash.mp4", "../x.mp4"]})
            self.assertNotEqual(code, 200)
        finally:
            g.close()


def two_projects(test):
    root = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-paste-"))
    test.addCleanup(shutil.rmtree, root, True)
    a, b = os.path.join(root, "a"), os.path.join(root, "b")
    for d in (a, b):
        os.makedirs(os.path.join(d, "media"))
    with open(os.path.join(a, "media", "bg.png"), "wb") as f:
        f.write(b"\x89PNG a background")
    with open(os.path.join(a, "media", "song.mp3"), "wb") as f:
        f.write(b"music")
    with open(os.path.join(a, "media", "show.mp4"), "wb") as f:
        f.write(b"a recording")
    with open(os.path.join(a, "media", "show.srt"), "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nHi\n")
    with open(os.path.join(b, "media", "bg.png"), "wb") as f:
        f.write(b"\x89PNG another file of that name")
    src = {"version": 1, "disc": {"label": "A", "standard": "NTSC", "aspect": "16:9"},
           "titles": [{"id": "t1", "name": "Show", "source": "media/show.mp4", "in": 3,
                       "subtitles": [{"file": "media/show.srt"}], "end_action": "menu:main",
                       "remote_menu": "main"}],
           "menus": [{"id": "main", "background": "media/bg.png", "audio": "media/song.mp3",
                      "buttons": [{"id": "play", "x": 10, "y": 10, "w": 80, "h": 30,
                                   "text": "Play", "action": "title:t1"},
                                  {"id": "more", "x": 10, "y": 60, "w": 80, "h": 30,
                                   "text": "More", "action": "menu:main"}]}]}
    dst = {"version": 1, "disc": {"label": "B", "standard": "NTSC", "aspect": "16:9"},
           "titles": [{"id": "t1", "source": "media/x.mp4"}],
           "menus": [{"id": "main", "buttons": [{"id": "play", "x": 0, "y": 0, "w": 50,
                                                 "h": 20, "text": "P", "action": "title:t1"}]}]}
    for d, data in ((a, src), (b, dst)):
        with open(os.path.join(d, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
    return a, b, src, dst


def payload(src_dir, kind, items):
    return {"type": clipboard.TYPE, "version": 1, "from": src_dir, "kind": kind, "items": items}


class TestPaste(unittest.TestCase):
    def test_menu_with_its_files(self):
        a, b, src, dst = two_projects(self)
        out, rep = clipboard.paste(payload(a, "menu", src["menus"]), dst, b)
        m = out["menus"][-1]
        self.assertEqual(m["id"], "main-2")
        self.assertEqual(rep["renamed"], {"main": "main-2"})
        self.assertEqual(m["background"], "media/bg_2.png")        # (another file there)
        self.assertEqual(m["audio"], "media/song.mp3")
        with open(os.path.join(b, "media", "bg_2.png"), "rb") as f:
            self.assertEqual(f.read(), b"\x89PNG a background")
        self.assertTrue(os.path.isfile(os.path.join(b, "media", "song.mp3")))
        # its link to itself follows the new id; title:t1 is this project's t1
        self.assertEqual([x["action"] for x in m["buttons"]], ["title:t1", "menu:main-2"])
        self.assertEqual(len(out["menus"]), 2)
        self.assertEqual(dst["menus"][0]["id"], "main")             # (data is not changed)

    def test_title_links_its_recording(self):
        a, b, src, dst = two_projects(self)
        out, rep = clipboard.paste(payload(a, "title", src["titles"]), dst, b)
        t = out["titles"][-1]
        self.assertEqual(t["id"], "t1-2")
        self.assertEqual(t["in"], 3)
        link = os.path.join(b, "media", "show.mp4")
        self.assertTrue(os.path.islink(link))
        self.assertEqual(os.path.realpath(link), os.path.join(a, "media", "show.mp4"))
        self.assertEqual(rep["linked"], ["media/show.mp4"])
        self.assertEqual(t["subtitles"][0]["file"], "media/show.srt")   # copied
        self.assertFalse(os.path.islink(os.path.join(b, "media", "show.srt")))
        # this project has a menu main: the links stay
        self.assertEqual(t["end_action"], "menu:main")
        out2, rep2 = clipboard.paste(payload(a, "title", src["titles"]),
                                     dict(dst, menus=[{"id": "m", "buttons": [
                                         {"id": "x", "x": 0, "y": 0, "w": 9, "h": 9,
                                          "action": "stop"}]}]), b, write=False)
        self.assertNotIn("end_action", out2["titles"][-1])
        self.assertEqual({u["key"] for u in rep2["unlinked"]}, {"end_action", "remote_menu"})

    def test_buttons_into_a_menu(self):
        a, b, src, dst = two_projects(self)
        items = [{"kind": "button", "it": dict(src["menus"][0]["buttons"][0],
                                               nav={"down": "more"})},
                 {"kind": "image", "it": {"file": "media/bg.png", "x": 0, "y": 0,
                                          "w": 10, "h": 10}}]
        out, rep = clipboard.paste(payload(a, "elements", items), dst, b, menu_id="main")
        m = out["menus"][0]
        self.assertEqual([x["id"] for x in m["buttons"]], ["play", "play-2"])
        self.assertNotIn("nav", m["buttons"][1])
        self.assertEqual(m["images"][0]["file"], "media/bg_2.png")
        with self.assertRaises(OncemoreError):
            clipboard.paste(payload(a, "elements", items), dst, b, menu_id="nope")

    def test_refuses_what_it_cannot_read(self):
        a, b, src, dst = two_projects(self)
        for bad in (None, {"type": "x"}, payload(a, "playlist", [{}]), payload(a, "menu", [])):
            with self.assertRaises(OncemoreError):
                clipboard.paste(bad, dst, b)
        with self.assertRaises(OncemoreError):
            clipboard.paste(payload(os.path.join(a, "gone"), "menu", src["menus"]), dst, b)
        # a path outside the project it came from is never copied
        items = [dict(src["menus"][0], background="../b/media/bg.png")]
        out, rep = clipboard.paste(payload(a, "menu", items), dst, b, write=False)
        self.assertEqual(out["menus"][-1]["background"], "../b/media/bg.png")
        self.assertEqual(rep["files"], ["media/song.mp3"])

    def test_server(self):
        a, b, src, dst = two_projects(self)
        g = GuiServer(b)
        try:
            code, r = g.call("/api/paste", "POST", {"payload": payload(a, "menu", src["menus"]),
                                                    "project": dst})
            self.assertEqual(code, 200, r)
            self.assertEqual(r["project"]["menus"][-1]["id"], "main-2")
            self.assertIn("media/bg_2.png", [x["path"] for x in r["media"]])
            code, r = g.call("/api/paste", "POST", {"payload": {"type": "x"}, "project": dst})
            self.assertEqual(code, 422, r)
            self.assertEqual(r.get("code"), "paste_nothing")
        finally:
            g.close()


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestEditApp(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-edit-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def project(self, d=None):
        with open(os.path.join(d or self.dir, "project.oncemore.json"), encoding="utf-8") as f:
            return json.load(f)

    def wait(self, page, test, what):
        for _ in range(150):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def page(self, browser, server, view, ctx=None):
        page = ctx.new_page() if ctx else \
            browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{server.base}/#token={server.app.token}")
        page.click(view, timeout=120000)
        return page, errors

    def title(self, tid, d=None):
        return next(t for t in self.project(d)["titles"] if t["id"] == tid)

    def test_start_and_end_from_the_preview(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page, errors = self.page(browser, self.s, ".nav-item[data-view=title][data-id=t1]")
            page.wait_for_selector("#trim-in-here")
            page.fill("#tc-input", "00:00:04")
            page.press("#tc-input", "Enter")
            page.click("#trim-in-here")
            # (the playhead is on a frame: 4.004 s at 29.97)
            self.wait(page, lambda: self.title("t1").get("in") == "00:00:04.004",
                      f"start not set from the playhead: {self.title('t1')}")
            page.wait_for_selector("#timeline .trim-shade[data-trim=in]")
            # a typed end; chapter 3 (16 s) is then outside and said to be dropped
            page.fill("#trim-out", "00:00:12")
            page.press("#trim-out", "Enter")
            self.wait(page, lambda: self.title("t1").get("out") == "00:00:12.000", "end not set")
            page.wait_for_selector("#trim-dropped")
            self.assertIn("1 chapters", page.inner_text("#trim-dropped"))
            page.wait_for_selector("#tl .trim-shade[data-trim=out]")
            # the build's view: one clip of the kept part, chapters moved to it
            t = build_project(self.project(), os.path.join(self.dir, "project.oncemore.json"),
                              check_files=False).title("t1")
            self.assertEqual([(c.start, c.end) for c in t.clips], [(4.004, 12.0)])
            self.assertEqual(t.chapters, [0.0, 3.996])
            # an end before the start is refused; Keep all takes both away
            page.fill("#trim-out", "00:00:02")
            page.press("#trim-out", "Enter")
            page.wait_for_timeout(300)
            self.assertEqual(self.title("t1").get("out"), "00:00:12.000")
            page.click("#trim-clear")
            self.wait(page, lambda: "in" not in self.title("t1") and "out" not in self.title("t1"),
                      "Keep all did not clear the start and end")
            self.assertEqual(errors, [])
            browser.close()

    def test_join_files_in_the_order_chosen(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page, errors = self.page(browser, self.s, ".nav-item[data-view=title][data-id=t1]")
            page.click(".media-item[data-media='media/sample_b.mp4']")
            page.click(".media-item[data-media='media/sample_a.mp4']", modifiers=[pagekeys.mod(page)])
            page.wait_for_selector("#join-files")
            page.click("#join-files")
            page.wait_for_selector("#join-ok")
            # (each row's file name; its ▲ is the row's button, §326)
            self.assertEqual(page.locator(".join-list li").evaluate_all(
                "(ls) => ls.map((l) => l.firstChild.textContent.trim())")[-2:],
                             ["sample_b.mp4", "sample_a.mp4"])
            page.fill("#join-name", "The whole show")
            page.click("#join-ok")
            self.wait(page, lambda: len(self.project()["titles"]) == 3, "no title joined")
            t = self.project()["titles"][-1]
            self.assertEqual(t["name"], "The whole show")
            self.assertEqual(t["clips"], [{"source": "media/sample_b.mp4"},
                                          {"source": "media/sample_a.mp4"}])
            self.assertEqual(errors, [])
            browser.close()

    def test_copy_a_menu_to_another_project(self):
        from .test_gui import TestGuiBrowser
        other = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-edit-gui-b-"))
        self.addCleanup(shutil.rmtree, other, True)
        b = GuiServer(other)
        self.addCleanup(b.close)
        b.call("/api/new", "POST", {"sample": True})
        with open(os.path.join(self.dir, "media", "logo.png"), "wb") as f:
            with open(os.path.join(self.dir, "media", "menu_bg.png"), "rb") as g:
                f.write(g.read())
        data = self.project()
        data["menus"][0]["images"] = [{"file": "media/logo.png", "x": 10, "y": 10, "w": 40, "h": 40}]
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            ctx = browser.new_context(viewport={"width": 1400, "height": 900}, locale="en-US")
            # (two windows, one clipboard)
            pa, errors_a = self.page(browser, self.s, ".nav-item[data-view=menu][data-id=main]", ctx)
            mod = pagekeys.mod(pa)                   # (⌘ on a Mac, Ctrl elsewhere)
            pa.keyboard.press(f"{mod}+c")
            pb, errors_b = self.page(browser, b, ".nav-item[data-view=title][data-id=t1]", ctx)
            pb.keyboard.press(f"{mod}+v")
            self.wait(pb, lambda: len(self.project(other)["menus"]) == 2, "menu not pasted")
            m = self.project(other)["menus"][1]
            self.assertEqual(m["id"], "main-2")
            self.assertEqual(m["images"][0]["file"], "media/logo.png")
            self.assertTrue(os.path.isfile(os.path.join(other, "media", "logo.png")))
            self.assertTrue(os.path.isfile(os.path.join(other, *m["background"].split("/"))))
            pb.wait_for_selector("#st-paste")
            # one Undo takes the paste back
            pb.click("body", position={"x": 700, "y": 880})
            pb.keyboard.press(f"{mod}+z")
            self.wait(pb, lambda: len(self.project(other)["menus"]) == 1, "undo kept the paste")
            # a title: its recording linked, not copied
            pa.click(".nav-item[data-view=title][data-id=t2]")
            pa.keyboard.press(f"{mod}+c")
            pb.click(".nav-item[data-view=title][data-id=t1]")
            pb.keyboard.press(f"{mod}+v")
            self.wait(pb, lambda: len(self.project(other)["titles"]) == 3, "title not pasted")
            t = self.project(other)["titles"][2]
            self.assertEqual(t["id"], "t2-2")
            src = os.path.join(other, *t["source"].split("/"))
            self.assertTrue(os.path.islink(src))
            self.assertEqual(os.path.realpath(src),
                             os.path.join(self.dir, "media", "sample_b.mp4"))
            self.assertEqual(errors_a + errors_b, [])
            browser.close()
