"""How long after a chapter's start its thumbnail is grabbed (DECISIONS §158)."""

import copy
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from oncemore import project as P
from oncemore.errors import ProjectError
from oncemore.scaffold import sample_project


def build(data):
    return P.build_project(data, "/virtual/project.oncemore.json", check_files=False)


def project(**disc):
    data = sample_project()
    data["disc"].update(disc)
    t = data["titles"][0]
    t["chapters"] = ["0", "10", "13", "20"]
    t["auto_chapter_menu"] = {"id": "chapters", "back": "menu:main"}
    data["menus"][0]["buttons"].append({
        "id": "c2", "label": "C2", "x": 100, "y": 300, "action": f"chapter:{t['id']}:2",
        "thumbnail": {"x": 400, "y": 300, "w": 160, "h": 90}})
    return data


def times(p):
    return ([b.thumb.time for b in p.menu("chapters").buttons if b.thumb],
            next(b for b in p.menu("main").buttons if b.id == "c2").thumb.time)


class TestThumbnailOffset(unittest.TestCase):

    def test_default_unchanged(self):
        self.assertEqual(times(build(project())), ([1.0, 11.0, 14.0, 21.0], 11.0))
        self.assertEqual(P.thumb_time([0, 10], 1), 11.0)

    def test_disc(self):
        # (3 s after the start, but no later than half way: 13 to 20 is 7 s)
        self.assertEqual(times(build(project(thumbnail_offset=3))),
                         ([3.0, 11.5, 16.0, 23.0], 11.5))
        self.assertEqual(times(build(project(thumbnail_offset=0))),
                         ([0.0, 10.0, 13.0, 20.0], 10.0))

    def test_well_into_long_acts(self):
        # (a stage that is still dark 10 s in: 30 or 45 s, up to 120 s;
        # a short chapter still gets half way at most, DECISIONS §177)
        data = project(thumbnail_offset=45)
        data["titles"][0]["chapters"] = ["0", "120", "300", "330"]
        self.assertEqual(times(build(data))[0], [45.0, 165.0, 315.0, 375.0])
        data = project(thumbnail_offset=120)
        data["titles"][0]["auto_chapter_menu"]["thumbnail_offset"] = 30
        data["titles"][0]["chapters"] = ["0", "100", "300"]
        self.assertEqual(times(build(data))[0], [30.0, 130.0, 330.0])

    def test_menu_overrides_disc(self):
        data = project(thumbnail_offset=3)
        data["titles"][0]["auto_chapter_menu"]["thumbnail_offset"] = 0.5
        self.assertEqual(times(build(data)), ([0.5, 10.5, 13.5, 20.5], 11.5))

    def test_retimed_with_it(self):
        p = build(project(thumbnail_offset=4))
        t = p.titles[0]
        t.chapters = [0.0, 30.0]
        P.retime_thumbs(p, t)
        self.assertEqual(times(p)[1], 34.0)
        self.assertEqual([b.thumb.time for b in p.menu("chapters").buttons if b.thumb][:2],
                         [4.0, 34.0])

    def test_the_last_chapter_ends_with_the_title(self):
        # (a 9 s title: the last chapter, from 6, is 3 s long, so its
        # thumbnail is at 7.5 s, not 11 s past the end; DECISIONS §171)
        p = build(project(thumbnail_offset=5))
        t = p.titles[0]
        t.chapters = [0.0, 6.0]
        P.retime_thumbs(p, t, 9.0)
        self.assertEqual([b.thumb.time for b in p.menu("chapters").buttons if b.thumb][:2],
                         [3.0, 7.5])
        self.assertEqual(P.thumb_time([0.0, 6.0], 1, 5.0, end=9.0), 7.5)
        self.assertEqual(P.thumb_time([0.0, 6.0], 1, 5.0), 11.0)   # (length not known)

    def test_clips_give_the_length(self):
        from oncemore import clips
        data = project(thumbnail_offset=5)
        t = data["titles"][0]
        del t["chapters"]
        t.pop("source", None)
        t["clips"] = [{"source": "media/a.mp4", "in": 0, "out": 6},
                      {"source": "media/b.mp4", "in": 0, "out": 3}]
        p = build(data)
        info = {"duration": 60.0, "has_video": True, "has_audio": True, "fps": 29.97}
        clips.apply(p, p.titles[0], lambda path: info)
        # (clip lengths are whole frames: 6.006 and 3.003 s)
        self.assertEqual([round(b.thumb.time, 1) for b in p.menu("chapters").buttons
                          if b.thumb], [3.0, 7.5])

    def test_out_of_range(self):
        # (NaN and infinity pass "at least" and "at most": DECISIONS §171)
        # (120.5 was refused here; no ceiling since §310: the offset is
        # never past half the chapter)
        for bad in (-0.5, "1", float("nan"), float("inf")):
            with self.subTest(bad=bad), self.assertRaises(ProjectError):
                build(project(thumbnail_offset=bad))
            data = project()
            data["titles"][0]["auto_chapter_menu"]["thumbnail_offset"] = bad
            with self.subTest(menu=bad), self.assertRaises(ProjectError):
                build(data)



@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class TestPreviewTimes(unittest.TestCase):
    """A menu's preview grabs the thumbnails the disc does (DECISIONS §171):
    a title made of clips measured, a recording's last chapter ending with it."""

    def test_preview_menu(self):
        from oncemore import cli, scaffold
        from oncemore.menu import MenuBuilder
        tmp = tempfile.mkdtemp(prefix="oncemore-thumbs-")
        self.addCleanup(shutil.rmtree, tmp, True)
        scaffold.init(tmp)
        path = os.path.join(tmp, "project.oncemore.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["disc"]["thumbnail_offset"] = 5
        t = data["titles"][0]
        del t["chapters"], t["source"]
        t["clips"] = [{"source": "media/sample_a.mp4", "in": 0, "out": 20},
                      {"source": "media/sample_b.mp4", "in": 0, "out": 2}]
        data["titles"][1]["chapters"] = [0, 8]
        data["titles"][1]["auto_chapter_menu"] = {"id": "chapters_b", "back": "menu:main"}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        seen = {}

        def preview(builder, menu, out, **kw):
            seen[menu.id] = [round(b.thumb.time, 1) for b in menu.buttons if b.thumb]
            raise RuntimeError("enough")
        with mock.patch.object(MenuBuilder, "preview", preview):
            for m in ("chapters", "chapters_b"):
                with self.assertRaises(RuntimeError):
                    cli.main(["preview-menu", path, "--menu", m, "-o",
                              os.path.join(tmp, "p.png")])
        # (chapters at each clip: 5 s in, and half way through the 2 s clip;
        # sample_b is 12 s long: its last chapter, from 8, 2 s in, not 5)
        self.assertEqual(seen, {"chapters": [5.0, 21.0], "chapters_b": [4.0, 10.0]})


if __name__ == "__main__":
    unittest.main()
