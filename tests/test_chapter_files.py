"""Chapter files (DECISIONS §249) and the planned rate over the show
(DECISIONS §250).

A title's chapters read from and written to the common chapter list forms
(HH:MM:SS.mmm lines, OGM-style CHAPTER01= text, Matroska chapter XML), on
the command line and in the app, each chapter on the frame its time falls
on as a chapter typed by hand; and the Check dialog's timeline of the
planned video and sound rates, from the bit budget.
"""

import json
import os
import random
import shutil
import tempfile
import unittest

from oncemore import build, chapterfile, encode
from oncemore.errors import OncemoreError
from oncemore.project import build_project, chapter_points, frame_at
from oncemore.scaffold import sample_project

from .helpers import json_lines, run_cli
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

NTSC, PAL, FILM, P5994 = (30000, 1001), (25, 1), (24000, 1001), (60000, 1001)

XML = """<?xml version="1.0" encoding="UTF-8"?>
<Chapters>
  <EditionEntry>
    <ChapterAtom><ChapterTimeStart>00:00:01.000000000</ChapterTimeStart></ChapterAtom>
  </EditionEntry>
  <EditionEntry>
    <EditionFlagDefault>1</EditionFlagDefault>
    <ChapterAtom>
      <ChapterTimeStart>00:00:00.000000000</ChapterTimeStart>
      <ChapterDisplay><ChapterString>Opening</ChapterString><ChapterLanguage>eng</ChapterLanguage></ChapterDisplay>
    </ChapterAtom>
    <ChapterAtom>
      <ChapterTimeStart>00:02:03.456789012</ChapterTimeStart>
      <ChapterDisplay><ChapterString>第一幕</ChapterString></ChapterDisplay>
      <ChapterAtom><ChapterTimeStart>00:02:30.000000000</ChapterTimeStart></ChapterAtom>
    </ChapterAtom>
    <ChapterAtom>
      <ChapterFlagHidden>1</ChapterFlagHidden>
      <ChapterTimeStart>00:03:00.000000000</ChapterTimeStart>
    </ChapterAtom>
    <ChapterAtom><ChapterTimeStart>00:04:00.000000000</ChapterTimeStart></ChapterAtom>
  </EditionEntry>
</Chapters>
"""


class TestParse(unittest.TestCase):
    def test_text(self):
        text = "# made by hand\n\n00:00:00.000 Opening\n1:02.5  Act 1 and 2\n00:10:00,250\n"
        self.assertEqual(chapterfile.parse(text), (
            [(0.0, "Opening"), (62.5, "Act 1 and 2"), (600.25, None)], "text"))

    def test_ogm(self):
        text = ("CHAPTER01=00:00:00.000\nCHAPTER01NAME=\nCHAPTER02=00:05:00.500\n"
                "CHAPTER02NAME=Act 1\r\nCHAPTER10=01:00:00.000\nCHAPTER10NAME=Encore\n")
        self.assertEqual(chapterfile.parse(text), (
            [(0.0, None), (300.5, "Act 1"), (3600.0, "Encore")], "ogm"))

    def test_xml(self):
        """The default edition's top-level atoms; a hidden one left out."""
        found, fmt = chapterfile.parse(XML)
        self.assertEqual(fmt, "xml")
        self.assertEqual([n for _, n in found], ["Opening", "第一幕", None])
        self.assertAlmostEqual(found[1][0], 123.456789012, places=9)
        self.assertEqual(found[2][0], 240.0)

    def test_a_start_at_zero_added_and_order(self):
        found, _ = chapterfile.parse("00:01:00 B\n00:00:30 A\n00:00:30 again\n")
        self.assertEqual(found, [(0.0, None), (30.0, "A"), (60.0, "B")])

    def test_errors(self):
        for text, code in (("00:00:00 a\nsoon b\n", "chapter_file_time"),
                           ("CHAPTER01=00:00:00\nTITLE=x\n", "chapter_file_line"),
                           ("CHAPTER01=00:00:00\nCHAPTER02NAME=x\n", "chapter_file_line"),
                           ("<Chapters><EditionEntry>", "chapter_file_xml"),
                           ("<!DOCTYPE x [<!ENTITY a 'b'>]><Chapters/>", "chapter_file_xml"),
                           ("<Tags/>", "chapter_file_xml"),
                           ("# nothing\n", "chapter_file_empty")):
            with self.assertRaises(OncemoreError, msg=text) as cm:
                chapterfile.parse(text)
            self.assertEqual(cm.exception.code, code, text)

    def test_decode(self):
        self.assertEqual(chapterfile.decode("\ufeff00:00:01 幕".encode("utf-8")), "00:00:01 幕")
        self.assertEqual(chapterfile.decode("00:00:01 幕".encode("cp932")), "00:00:01 幕")
        self.assertEqual(chapterfile.decode("00:00:01 幕".encode("utf-16")), "00:00:01 幕")


class TestFrames(unittest.TestCase):
    def test_keep_frame(self):
        """The millisecond kept starts the same frame as the file's time,
        even where the nearest millisecond would start another."""
        rnd = random.Random(249)
        for fps in (NTSC, PAL, FILM, P5994):
            num, den = fps
            for _ in range(2000):
                t = rnd.uniform(0, 7200)
                kept = chapterfile.keep_frame(t, fps)
                self.assertEqual(frame_at(kept, fps), frame_at(t, fps), (fps, t))
                self.assertLess(abs(kept - t), 0.0011)
                self.assertEqual(kept, round(kept, 3))
            # a frame's own start, and a time a hair before it
            for f in (1, 30, 1799, 107892):
                start = f * den / num
                for t in (start, start - 0.0004, start + 0.0004):
                    self.assertEqual(frame_at(chapterfile.keep_frame(t, fps), fps),
                                     frame_at(t, fps), (fps, t))
        # (where rounding to the nearest millisecond moves a chapter a frame)
        t = 10.01004
        self.assertNotEqual(frame_at(round(t, 3), NTSC), frame_at(t, NTSC))
        self.assertEqual(frame_at(chapterfile.keep_frame(t, NTSC), NTSC), frame_at(t, NTSC))

    def test_round_trip(self):
        chapters = [(0.0, None), (62.562, "Act 1"), (600.25, "第二幕")]
        for fmt in chapterfile.FORMATS:
            self.assertEqual(chapterfile.parse(chapterfile.write(chapters, fmt), fmt)[0],
                             chapters, fmt)


class TestCli(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-chf-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "project.oncemore.json")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(sample_project(), f)

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_import_and_export(self):
        src = os.path.join(self.dir, "show.xml")
        with open(src, "w", encoding="utf-8") as f:
            f.write(XML.replace("00:04:00", "00:00:20").replace("00:02:03.456789012",
                                                                   "00:00:10.010040000"))
        rc, out, err = run_cli("--json", "import-chapters", self.dir, src, "--title", "t1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(json_lines(out)[-1]["format"], "xml")
        got = self.project()["titles"][0]["chapters"]
        # (10.01004 s is frame 301 at 29.97; 10.010, the nearest millisecond,
        # would be frame 300)
        self.assertEqual(got, [{"time": "00:00:00.000", "name": "Opening"},
                               {"time": "00:00:10.011", "name": "第一幕"}, "00:00:20.000"])
        p = build_project(self.project(), self.path, check_files=False)
        self.assertEqual(chapter_points(p.titles[0].chapters, NTSC),
                         chapter_points([0, 10.01004, 20], NTSC))
        self.assertEqual(p.titles[0].chapter_names, ["Opening", "第一幕", None])
        # out again, in each form, and back: the same chapters
        for fmt in ("text", "ogm", "xml"):
            dest = os.path.join(self.dir, f"out-{fmt}.{'xml' if fmt == 'xml' else 'txt'}")
            rc, out, err = run_cli("export-chapters", self.dir, "--title", "t1",
                                   "--format", fmt, "-o", dest)
            self.assertEqual(rc, 0, err)
            with open(dest, encoding="utf-8") as f:
                self.assertEqual(chapterfile.parse(f.read())[0],
                                 [(0.0, "Opening"), (10.011, "第一幕"), (20.0, None)], fmt)
        rc, out, err = run_cli("export-chapters", self.dir, "--title", "t1")
        self.assertEqual(out.splitlines(), ["00:00:00.000 Opening", "00:00:10.011 第一幕",
                                            "00:00:20.000"])

    def test_not_written_invalid(self):
        """Fewer chapters than a link needs: the project is not changed."""
        data = self.project()
        data["menus"][0]["buttons"][0]["action"] = "chapter:t1:3"
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        src = os.path.join(self.dir, "c.txt")
        with open(src, "w", encoding="utf-8") as f:
            f.write("00:00:00 one\n")
        rc, out, err = run_cli("import-chapters", self.dir, src, "--title", "t1")
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.project(), data)
        rc, out, err = run_cli("import-chapters", self.dir, src)      # (two titles)
        self.assertNotEqual(rc, 0)
        self.assertIn("--title", err + out)


class TestBudgetStart(unittest.TestCase):
    def test_titles_one_after_another(self):
        p = build_project(sample_project(), "/virtual/project.oncemore.json", check_files=False)
        infos = {t.id: {"duration": d} for t, d in zip(p.titles, (24.0, 12.0))}
        plan = encode.plan_bitrate([(24.0, 192_000), (12.0, 192_000)], p.disc.capacity, 10)
        b = build.budget(p, infos, plan)
        self.assertEqual([(x["start"], x["seconds"]) for x in b["titles"]], [(0.0, 24.0), (24.0, 12.0)])


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-chf-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def open(self, p, view, locale="en-US"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors

    def wait(self, page, test, what):
        for _ in range(150):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def test_api(self):
        code, r = self.s.call("/api/chapter_file?title=t1", "POST",
                              raw="CHAPTER01=00:00:00\nCHAPTER02=00:00:05.0005\n"
                                  "CHAPTER02NAME=二\n".encode("cp932"))
        self.assertEqual(code, 200, r)
        self.assertEqual(r, {"format": "ogm", "chapters": [{"time": 0.0, "name": ""},
                                                           {"time": 5.0, "name": "二"}]})
        code, r = self.s.call("/api/chapter_file?title=t1", "POST", raw=b"soon\n")
        self.assertEqual((code, r.get("code")), (422, "chapter_file_time"), r)

    def test_import_and_export_in_the_app(self):
        src = os.path.join(self.dir, "list.txt")
        with open(src, "w", encoding="utf-8") as f:
            f.write("00:00:00.000 Start\n00:00:05.000 Middle\n00:00:12.500 Late\n00:01:00 Past the end\n")
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            said = []
            page.on("dialog", lambda d: (said.append(d.message), d.accept()))
            with page.expect_file_chooser() as fc:
                page.click("#ch-import")
            fc.value.set_files(src)
            self.wait(page, lambda: isinstance(self.project()["titles"][0]["chapters"][0], dict),
                      "chapters not imported")
            self.assertEqual(self.project()["titles"][0]["chapters"],
                             [{"time": "00:00:00", "name": "Start"},
                              {"time": "00:00:05.000", "name": "Middle"},
                              {"time": "00:00:12.500", "name": "Late"}])
            self.wait(page, lambda: said, "no message")
            self.assertIn("3 chapters", said[0])
            self.assertIn("1 chapter(s) after the end", said[0])
            # out again, as Matroska XML, into exports/
            page.click("#ch-export")
            page.click("[data-chf=xml]")
            page.locator(".mono", has_text="exports/").wait_for()
            out = os.path.join(self.dir, "exports", "t1-chapters.xml")
            with open(out, encoding="utf-8") as f:
                self.assertEqual(chapterfile.parse(f.read()),
                                 ([(0.0, "Start"), (5.0, "Middle"), (12.5, "Late")], "xml"))
            browser.close()
        self.assertEqual(errors, [])

    def test_rate_timeline(self):
        """Check: the planned rates over the show, a bar a title as long as
        it lasts, the sound above the picture, chapters ticked."""
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            page.evaluate("window.oncemoreCommand('check')")
            page.locator("#rate-timeline").wait_for(timeout=120000)
            bars = page.locator("#rate-timeline .rt-title")
            self.assertEqual(bars.count(), 2)
            w = [float(bars.nth(i).locator(".rt-video").get_attribute("width")) for i in range(2)]
            x = [float(bars.nth(i).locator(".rt-video").get_attribute("x")) for i in range(2)]
            self.assertAlmostEqual(w[0] / w[1], 2.0, places=1)        # 24 s and 12 s
            self.assertEqual((x[0], x[1]), (0.0, w[0]))
            self.assertEqual(bars.nth(0).locator(".rt-audio").count(), 1)
            self.assertEqual(bars.nth(0).locator(".rt-ch").count(), 2)  # at 8 s and 16 s
            self.assertEqual(page.locator("#rate-timeline .rt-avg").count(), 1)
            browser.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
