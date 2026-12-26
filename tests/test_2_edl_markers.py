"""Chapters from an editing program's markers, an EDL (DECISIONS §572; rust/src/edl.rs, oncemore/gui/static/app.js edlBox)."""

import os
import shutil
import tempfile
import unittest

from .engine20 import Case
from .test_dialogs_470 import over

MARKS = [("Blue", "Opening", "14:03:01;00"), ("Red", "花のワルツ", "14:03:02;30"), ("Blue", "", "14:03:03;10"), ("Red", "A | B", "14:03:05;00"), ("Red", "too near", "14:03:05;25"),
         ("Green", "after the end", "14:09:00;08")]


def edl(marks=MARKS, title="SHOW"):
    """As DaVinci Resolve writes a timeline's markers."""
    out = f"TITLE: {title}\nFCM: DROP FRAME\n\n"
    for i, (color, name, at) in enumerate(marks, 1):
        end = at[:-2] + f"{int(at[-2:]) + 1:02}"
        out += f"{i:03}  001      V     C        {at} {end} {at} {end}  \n |C:ResolveColor{color} |M:{name} |D:1\n\n"
    return out


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Markers(Case):
    @classmethod
    def setUpClass(cls):
        cls.media = tempfile.mkdtemp(prefix="oncemore-edl-")
        cls.addClassCleanup(shutil.rmtree, cls.media, True)
        for name, code in (("plain", []), ("timed", ["-timecode", "14:03:00;04"]), ("camera", ["-timecode", "02:00:00;00"])):
            cls().ffmpeg("-y", "-f", "lavfi", "-i", "testsrc=s=160x90:r=60000/1001:d=6", "-c:v", "libx264", "-preset", "ultrafast", *code, os.path.join(cls.media, name + ".mov"))

    def disc(self, video):
        d = self.folder({"version": 1, "disc": {"label": "SHOW", "standard": "NTSC", "aspect": "16:9"}, "titles": [{"id": "t1", "name": "本番", "source": "media/a.mov"}]})
        os.makedirs(os.path.join(d, "media"))
        shutil.copy(os.path.join(self.media, video + ".mov"), os.path.join(d, "media", "a.mov"))
        return d

    def ask(self, server, more="", text=None, code=200):
        got, r = server.call("/api/chapter_file?title=t1&length=6" + more, "POST", raw=(text or edl()).encode())[:2]
        self.assertEqual(got, code, r)
        return r

    def test_the_video_says_where_it_starts(self):
        r = self.ask(self.serve(self.disc("timed")))
        self.assertEqual((r["format"], r["from"], r["start"]), ("edl", "video", "14:03:00;04"))
        self.assertEqual([(c["color"], c["name"]) for c in r["chapters"]], [(c, n) for c, n, _ in MARKS])
        # (each on the disc's frame its time falls on)
        for c, want in zip(r["chapters"], (0.935, 2.436, 3.103, 4.938, 5.355)):
            self.assertAlmostEqual(c["time"], want, delta=0.034)

    def test_without_a_timecode_the_first_marker_or_what_is_typed(self):
        for video in ("plain", "camera"):  # (a camera's own timecode is not the timeline's)
            server = self.serve(self.disc(video))
            r = self.ask(server)
            self.assertEqual((r["from"], r["chapters"][0]["time"]), ("first", 0.0), video)
            r = self.ask(server, "&start=14:03:00;04")
            self.assertEqual(r["from"], "given")
            self.assertAlmostEqual(r["chapters"][0]["time"], 0.935, delta=0.034)
        self.assertEqual(self.ask(server, "&start=soon", code=422)["code"], "edl_start")
        cuts = "TITLE: X\n001  AX       V     C        00:00:00:00 00:00:05:00 01:00:00:00 01:00:05:00\n"
        self.assertEqual(self.ask(server, text=cuts, code=422)["code"], "edl_no_markers")

    def test_the_colours_chosen_become_chapters(self):
        folder = self.disc("timed")
        server = self.serve(folder)
        path = os.path.join(self.media, "marks.edl")
        with open(path, "w", encoding="utf-8") as f:
            f.write(edl())
        with self.page(server, "ja-JP", (1400, 900)) as page:
            page.evaluate("select('title', 't1')")
            with page.expect_file_chooser() as chosen:
                page.click("#ch-import")
            chosen.value.set_files(path)
            page.wait_for_selector("#edl-go")
            rows = lambda: page.evaluate("[...document.querySelectorAll('#edl-list > div')].map((x) => x.innerText.split(/\\s+/).slice(1).join(' '))")
            self.assertEqual(rows(), ["Opening", "花のワルツ", "名前なし", "A | B", "too near"])
            self.assertIn("1 個は入れません", page.inner_text("#edl-out"))
            self.assertEqual(over(page, ".modal-card"), [])
            if os.environ.get("EDL_SHOT"):
                page.screenshot(path=os.environ["EDL_SHOT"])
            page.click("[data-edl='0']")  # (blue: off)
            self.assertEqual(rows(), ["花のワルツ", "A | B", "too near"])
            page.fill("#edl-start", "14:03:02;30")
            page.press("#edl-start", "Tab")
            page.wait_for_function("() => document.querySelector('#edl-list > div').innerText.startsWith('00:00:00.000')")
            page.fill("#edl-start", "nonsense")
            page.press("#edl-start", "Tab")
            page.wait_for_function("() => document.querySelector('#edl-go').disabled")
            page.fill("#edl-start", "14:03:00;04")
            page.press("#edl-start", "Tab")
            page.wait_for_function("() => !document.querySelector('#edl-go').disabled")
            page.click("#edl-go")
            self.saved(page)
            chapters = self.read(folder)["titles"][0]["chapters"]
            self.assertEqual([c.get("name") if isinstance(c, dict) else None for c in chapters], [None, "花のワルツ", "A | B"])


    def test_the_command_takes_the_same_file(self):
        path = os.path.join(self.media, "command.edl")
        with open(path, "w", encoding="utf-8") as f:
            f.write(edl())
        folder = self.disc("timed")
        self.cli("import-chapters", folder, path, "--color", "red, green")
        chapters = self.read(folder)["titles"][0]["chapters"]
        self.assertEqual([c.get("name") if isinstance(c, dict) else None for c in chapters], [None, "花のワルツ", "A | B"])
        self.cli("import-chapters", folder, path, "--start", "14:03:01;04")
        self.assertEqual([c.get("name") if isinstance(c, dict) else None for c in self.read(folder)["titles"][0]["chapters"]], [None, "花のワルツ", None, "A | B"])
        self.assertIn("give --start", self.cli("import-chapters", folder, path, "--start", "20:00:00;00", ok=False).stderr)


if __name__ == "__main__":
    unittest.main()
