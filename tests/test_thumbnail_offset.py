"""How long after a chapter's start its thumbnail is grabbed (DECISIONS §158)."""

import copy
import unittest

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
        for bad in (-0.5, 10.5, "1", float("nan"), float("inf")):
            with self.subTest(bad=bad), self.assertRaises(ProjectError):
                build(project(thumbnail_offset=bad))
            data = project()
            data["titles"][0]["auto_chapter_menu"]["thumbnail_offset"] = bad
            with self.subTest(menu=bad), self.assertRaises(ProjectError):
                build(data)


if __name__ == "__main__":
    unittest.main()
