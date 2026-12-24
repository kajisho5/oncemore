"""What a review of 2.0 found (DECISIONS §551 to §556): names as long as a disk takes, a copy that cannot be finished,
a workbook that unpacks into gigabytes, the app's pipe, and two answers that came too late."""
import contextlib
import json
import os
import re
import shutil
import socket
import tempfile
import unittest
import urllib.parse
import zipfile
from unittest import mock

from oncemore import namelist, writes
from tests import test_gui
from tests.test_assistant import until
from tests.test_dark_465 import make_project

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRT = b"1\n00:00:01,000 --> 00:00:02,500\nHello\n"


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-551-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def serve(self, folder, free=None):
        """The app on a folder; with `free` its disk has so many bytes left."""
        if free is not None:
            p = mock.patch.dict(os.environ, {"ONCEMORE_TEST_FREE_SPACE": str(free)}) if test_gui.ENGINE else \
                mock.patch("oncemore.space.shutil.disk_usage", lambda _: mock.Mock(free=free))
            p.start()
            self.addCleanup(p.stop)
        s = test_gui.GuiServer(folder)
        self.addCleanup(s.close)
        return s

    def file(self, *path, data=SRT):
        full = os.path.join(self.dir, *path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
        return full


class LongNames(Case):
    """255 is what a name may have on every disk: letters on a Mac, bytes elsewhere."""
    LONG = "n" * 251 + ".srt"

    def test_helpers(self):
        full = self.file(self.LONG)
        self.assertTrue(writes.fits(full))
        self.assertFalse(writes.fits(full + "x"))
        self.assertEqual(writes.beside("/a/b.srt", ".bak"), "/a/b.srt.bak")
        short = writes.beside(full, ".bak")
        self.assertRegex(short, r"^" + re.escape(self.dir) + r"/[0-9a-f]{8}\.bak$")
        self.assertEqual(short, writes.beside(full, ".bak"))
        self.assertEqual([os.path.basename(writes.numbered(self.dir, "a", ".srt", n)) for n in (1, 2)], ["a.srt", "a-2.srt"])
        self.assertEqual(os.path.basename(writes.numbered(self.dir, "n" * 300, ".srt", 12)), "n" * 248 + "-12.srt")

    def test_import_link_save_and_export(self):
        s = self.serve(os.path.join(self.dir, "p"))
        up = lambda name: s.call("/api/upload?name=" + urllib.parse.quote(name), "POST", raw=SRT)  # noqa: E731
        status, r = up(self.LONG)
        self.assertEqual((status, r["path"]), (200, "media/" + self.LONG))
        cut = "media/" + "n" * 249 + "-2.srt"
        self.assertEqual(up(self.LONG)[1]["path"], cut)
        # a link beside them, to a file of that name elsewhere
        status, r = s.call("/api/link_media", "POST", {"path": self.file("far", self.LONG)})
        self.assertEqual((status, r.get("path")), (200, "media/" + "n" * 249 + "-3.srt"))
        # its subtitles saved: the file as it was is kept
        cues = [{"start": 1, "end": 2, "text": "Other"}]
        status, r = s.call("/api/subtitles?path=media/" + self.LONG, "PUT", {"cues": cues})
        self.assertEqual((status, r["cues"]), (200, 1))
        with open(os.path.join(self.dir, "p", r["backup"]), "rb") as f:
            self.assertEqual(f.read(), SRT)
        # and written out, twice
        out = [s.call("/api/export", "POST", {"kind": "subtitles", "path": "media/" + self.LONG})[1]["path"] for _ in range(2)]
        self.assertEqual(out, ["exports/" + self.LONG, "exports/" + "n" * 249 + "-2.srt"])
        self.assertEqual([n for n in os.listdir(os.path.join(self.dir, "p", "media")) if n.endswith((".part", ".tmp"))], [])

    def test_a_title_longer_than_a_name(self):
        """A file named after what a person wrote: cut, not refused."""
        s = self.serve(os.path.join(self.dir, "p"))
        status, r = s.call("/api/upload?name=" + urllib.parse.quote("発表会" * 120 + ".srt"), "POST", raw=SRT)
        self.assertEqual(status, 200)
        name = os.path.basename(r["path"])
        self.assertTrue(name.startswith("発表会発表会") and name.endswith(".srt"), name)
        self.assertGreater(len(name), 80)


class SaveAs(Case):
    def project(self):
        d = os.path.join(self.dir, "p")
        self.file("p", "media", "one.bin", data=b"x" * 50_000)
        self.file("p", "output", "disc.iso", data=b"x" * 900_000)
        self.file("p", "project.oncemore.json", data=json.dumps({"version": 1, "disc": {"label": "ONE"}, "titles": [], "menus": []}).encode())
        return d

    def test_no_room_for_it(self):
        s, dest = self.serve(self.project(), free=40_000), os.path.join(self.dir, "copy")
        status, r = s.call("/api/save_as", "POST", {"path": dest})
        self.assertEqual((status, r["problem"]), (422, "no_space"))
        self.assertFalse(os.path.exists(dest))

    def test_room_for_what_is_copied(self):
        """The disc in output/ is made again, not copied: it is not counted."""
        s, dest = self.serve(self.project(), free=200_000), os.path.join(self.dir, "copy")
        status, r = s.call("/api/save_as", "POST", {"path": dest})
        self.assertEqual((status, r.get("dir")), (200, dest))
        self.assertEqual(sorted(os.listdir(dest)), ["media", "project.oncemore.json"])

    def test_what_cannot_be_finished_leaves_nothing(self):
        s = self.serve(self.project())
        # (what cannot be read, for whoever runs this: a socket)
        odd = os.path.join(self.dir, "p", "media", "s")
        # (by its name alone: a Mac's folder for temporary files is longer than the path of a socket may be)
        with socket.socket(socket.AF_UNIX) as x, contextlib.chdir(os.path.dirname(odd)):
            x.bind("s")
        new, empty = os.path.join(self.dir, "new"), os.path.join(self.dir, "empty")
        os.makedirs(empty)
        for dest in (new, empty):
            self.assertGreaterEqual(s.call("/api/save_as", "POST", {"path": dest})[0], 400)
        self.assertFalse(os.path.exists(new))
        self.assertEqual(os.listdir(empty), [])
        # the same folder can be named again
        os.remove(odd)
        self.assertEqual(s.call("/api/save_as", "POST", {"path": new})[0], 200)


class Workbook(Case):
    def book(self, size):
        """A real list of names whose directory says that its sheet is `size` bytes long."""
        path = os.path.join(self.dir, "names.xlsx")
        namelist.write_template(path)
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if n.startswith("xl/worksheets/")).encode()
        with open(path, "rb") as f:
            data = bytearray(f.read())
        at = data.rindex(name) - 46
        self.assertEqual(bytes(data[at:at + 4]), b"PK\x01\x02")
        if size is not None:
            data[at + 24:at + 28] = size.to_bytes(4, "little")
        return bytes(data)

    def test_a_part_too_large(self):
        s = self.serve(os.path.join(self.dir, "p"))
        post = lambda data: s.call("/api/names?name=names.xlsx", "POST", raw=data)  # noqa: E731
        self.assertIn("no names found", post(self.book(None))[1]["error"])        # (read: the template, nothing filled in)
        for size in (300 << 20, 10):        # (says that it is huge; says that it is small, and is not)
            status, r = post(self.book(size))
            self.assertEqual(status, 422, size)
            self.assertIn("cannot read it as an Excel workbook", r["error"])


class Pipe(unittest.TestCase):
    def test_the_apps_handler_ends(self):
        """At the end of a pipe a handler is called again and again, for nothing, until it is taken away."""
        with open(os.path.join(ROOT, "macos", "Oncemore", "main.swift"), encoding="utf-8") as f:
            src = f.read()
        bodies = re.findall(r"readabilityHandler = \{(.*?)\n        \}", src, re.S)
        self.assertTrue(bodies)
        for b in bodies:
            self.assertIn("if data.isEmpty { handle.readabilityHandler = nil; return }", b)


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class Page(Case):
    OTHER = {"type": "oncemore/clipboard", "version": 1, "from": "/elsewhere", "kind": "title",
             "items": [{"id": "far", "name": "FROM ELSEWHERE", "source": "media/far.mp4"}]}

    def open(self, p):
        d = os.path.join(self.dir, "p")
        os.makedirs(d)
        make_project(d)
        s = self.serve(d)
        browser = test_gui.TestGuiBrowser.launch(None, p)
        page = browser.new_page(viewport={"width": 1400, "height": 860}, locale="en-US")
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.goto(f"{s.base}/#token={s.app.token}")
        until(page, "S.project && S.project.titles.length === 1")
        return s, browser, page

    def test_paste_takes_the_newest_copy(self):
        with sync_playwright() as p:
            _, browser, page = self.open(p)
            # a clipboard of the test's own: slow, and one that may refuse the page
            page.evaluate("""(other) => {
              window.board = { text: JSON.stringify(other), refuse: false, foreign: [] };
              Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
                writeText: (x) => new Promise((ok, no) => setTimeout(() => (board.refuse ? no(new Error('no')) : (board.text = x, ok())), 150)),
                readText: async () => board.text } });
              pasteForeign = async (pl) => { board.foreign.push(pl.items[0].name); };
              select('title', P().titles[0].id);
            }""", self.OTHER)
            # copied here, and pasted before the browser has written it
            page.evaluate("async () => { runCommand('copy'); await pasteClipboard(); }")
            self.assertEqual(page.evaluate("[board.foreign, P().titles.length]"), [[], 2])
            # the browser refuses: what lies there is older than this copy
            page.evaluate("(other) => { board.text = JSON.stringify(other); board.refuse = true; select('title', P().titles[0].id); }", self.OTHER)
            page.evaluate("async () => { runCommand('copy'); await pasteClipboard(); }")
            self.assertEqual(page.evaluate("[board.foreign, P().titles.length]"), [[], 3])
            # copied in the other window since: that is what Paste brings
            page.evaluate("(other) => { other.items[0].name = 'NEWER'; board.text = JSON.stringify(other); }", self.OTHER)
            page.evaluate("async () => { await pasteClipboard(); }")
            self.assertEqual(page.evaluate("[board.foreign, P().titles.length]"), [["NEWER"], 3])
            self.assertEqual(self.errors, [])
            browser.close()

    def test_an_answer_for_a_project_that_was_left(self):
        """Which videos are encoded, asked of one project, is not said of the next one opened."""
        with sync_playwright() as p:
            s, browser, page = self.open(p)
            new, held = os.path.join(self.dir, "new"), []
            os.makedirs(new)
            make_project(new)
            page.route("**/api/encode_status", lambda route: held.append(route))
            # (with an edit not saved yet the page sends the project itself)
            page.evaluate("S.saveState = 'dirty'; refreshEncodeStatus()")
            for _ in range(100):
                if held:
                    break
                page.wait_for_timeout(50)
            self.assertTrue(held)
            page.evaluate("(r) => projectSwitched(r)", s.call("/api/switch", "POST", {"path": new})[1])
            with page.expect_response("**/api/encode_status") as answer:
                held[0].continue_()
            self.assertEqual(answer.value.status, 200)
            answer.value.finished()
            page.evaluate("() => new Promise((ok) => requestAnimationFrame(() => setTimeout(ok, 0)))")
            self.assertEqual(page.evaluate("[S.encStatus, S.encPlan]"), [None, None])
            self.assertEqual(self.errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
