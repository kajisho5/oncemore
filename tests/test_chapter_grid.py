"""The chapter menu's grid: how many pictures a page, their sizes and the
margin (DECISIONS §157)."""

import copy
import unittest

from oncemore import project as P
from oncemore.errors import ProjectError
from oncemore.scaffold import sample_project


def build(data):
    return P.build_project(data, "/virtual/project.oncemore.json", check_files=False)


def chaptered(n=14, standard="NTSC", aspect="16:9", fmt="dvd", **spec):
    data = sample_project()
    data["disc"]["standard"] = standard
    data["disc"]["aspect"] = aspect
    if fmt == "bluray":
        data["disc"]["format"] = "bluray"
    t = data["titles"][0]
    t["chapters"] = [f"00:00:{i * 2:02d}" for i in range(n)]
    t["auto_chapter_menu"] = dict({"id": "chapters", "back": "menu:main"}, **spec)
    return data


def boxes(menu):
    """Every button's picture and label as (x0, y0, x1, y1), label height
    taken as its size."""
    out = []
    for b in menu.buttons:
        if b.thumb:
            out.append((b.thumb.x, b.thumb.y, b.thumb.x + b.thumb.w, b.thumb.y + b.thumb.h))
        out.append((b.x, b.y, b.x + 1, b.y + b.size))
    return out


class TestDefaultUnchanged(unittest.TestCase):
    """Six a page with nothing set: 1.5.4's layout until 1.6.6 (thumbnails
    180 x 120 from x 54, the heading at y 30, BACK at y 420); since §197
    the page is inside the title-safe area."""

    def test_grid(self):
        self.assertEqual(P.chapter_grid(6, 720, 480), {
            "cols": 3, "rows": 2, "thumb_w": 141, "thumb_h": 94, "xs": [97, 289, 481],
            "row_y": [90, 240], "label_xs": [97, 289, 481], "label_w": 155, "left": 97})
        self.assertEqual(P.chapter_grid(6, 720, 576), {
            "cols": 3, "rows": 2, "thumb_w": 146, "thumb_h": 117, "xs": [95, 287, 479],
            "row_y": [108, 293], "label_xs": [95, 287, 479], "label_w": 157, "left": 95})
        self.assertEqual(P.chapter_grid(6, 1920, 1080), {
            "cols": 3, "rows": 2, "thumb_w": 426, "thumb_h": 240, "xs": [235, 747, 1259],
            "row_y": [202, 569], "label_xs": [235, 747, 1259], "label_w": 457, "left": 235})

    def test_menus(self):
        p = build(chaptered(standard="PAL"))
        m = p.menu("chapters")
        got = [(b.id, b.x, b.y, b.size, b.thumb and (b.thumb.x, b.thumb.y, b.thumb.w,
                                                    b.thumb.h)) for b in m.buttons]
        self.assertEqual(got, [
            ("ch1", 95, 233, 22, (95, 108, 146, 117)),
            ("ch2", 287, 233, 22, (287, 108, 146, 117)),
            ("ch3", 479, 233, 22, (479, 108, 146, 117)),
            ("ch4", 95, 418, 22, (95, 293, 146, 117)),
            ("ch5", 287, 418, 22, (287, 293, 146, 117)),
            ("ch6", 479, 418, 22, (479, 293, 146, 117)),
            ("back", 95, 473, 26, None),
            ("next", 560, 473, 26, None)])
        self.assertEqual((m.texts[0].x, m.texts[0].y, m.texts[0].size), (95, 58, 32))
        self.assertEqual([x.id for x in p.menus if x.generated], ["chapters", "chapters_2", "chapters_3"])


class TestPerPage(unittest.TestCase):

    def test_every_count(self):
        for n in range(1, 13):
            for std in ("NTSC", "PAL"):
                for asp in ("16:9", "4:3"):
                    for fmt in ("dvd", "bluray"):
                        with self.subTest(n=n, std=std, asp=asp, fmt=fmt):
                            p = build(chaptered(n=25, standard=std, aspect=asp, fmt=fmt,
                                                chapters_per_page=n))
                            pages = [m for m in p.menus if m.generated]
                            self.assertEqual(len(pages), -(-25 // n))
                            first = [b for b in pages[0].buttons if b.thumb]
                            self.assertEqual(len(first), n)
                            self.assertLessEqual(len(pages[0].buttons), P.MAX_BUTTONS)
                            cols, rows = P.CHAPTER_GRIDS[n]
                            self.assertEqual(len({b.thumb.x for b in first}), min(cols, n))
                            self.assertEqual(len({b.thumb.y for b in first}), rows)
                            self.assertNoneOverlap(pages[0], p.disc)

    def assertNoneOverlap(self, menu, disc):
        bx = boxes(menu)
        thumbs = [b.thumb for b in menu.buttons if b.thumb]
        for t in thumbs:
            self.assertGreaterEqual(t.x, 0)
            self.assertLessEqual(t.x + t.w, disc.width)
        for i, a in enumerate(bx):
            for b in bx[i + 1:]:
                inter = a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
                self.assertFalse(inter, (menu.id, a, b))

    def test_labels_stay_on_the_screen(self):
        # (a label starts at its picture: the last column's, and one
        # picture's, ran past the right edge; DECISIONS §171)
        for w, h in ((720, 480), (720, 576), (1920, 1080)):
            for margin in (0, 54, 100):
                for n in range(1, 13):
                    try:
                        g = P.chapter_grid(n, w, h, margin=margin)
                    except ValueError:
                        continue
                    with self.subTest(w=w, margin=margin, n=n):
                        # (a label ends at its column's right, the margin
                        # at the last; §197)
                        self.assertLessEqual(max(g["label_xs"]) + g["label_w"],
                                             w - min(margin, 36))
                        self.assertGreaterEqual(g["label_w"], g["thumb_w"])

    def test_back_prev_next_go_among_themselves(self):
        # (on a page without PREV, Right on BACK went up into the pictures;
        # DECISIONS §171)
        import tempfile
        from oncemore.menu import MenuBuilder
        for n in (5, 6, 7, 8, 9, 12):
            p = build(chaptered(n=2 * n + 1, chapters_per_page=n))   # (3 pages)
            for m in (x for x in p.menus if x.generated):
                with tempfile.TemporaryDirectory() as work:
                    nav = {g.id: g.nav for g in MenuBuilder(p, work).layout(m)}
                row = [i for i in ("back", "prev", "next") if i in nav]
                with self.subTest(n=n, page=m.id, row=row):
                    self.assertGreater(len(row), 1)
                    for i, b in enumerate(row):
                        self.assertEqual(nav[b]["right"], row[(i + 1) % len(row)])
                        self.assertEqual(nav[b]["left"], row[i - 1])

    def test_laid_out_apart(self):
        # (laid out as a build lays the buttons out: a picture's button
        # reaches 10 pixels past its frame, its label's 6)
        import tempfile
        from oncemore.menu import MenuBuilder
        for n in range(1, 13):
            for sizes in ({}, {"label_size": 40, "nav_size": 40, "margin": 0},
                          {"label_size": 30, "heading_size": 60, "margin": 100}):
                with self.subTest(n=n, **sizes):
                    try:
                        p = build(chaptered(n=n, chapters_per_page=n, back="menu:main",
                                            label_format="Chapter number {n}", **sizes))
                    except ProjectError as e:
                        # (three rows with the biggest labels: refused, said why)
                        self.assertTrue(sizes and P.CHAPTER_GRIDS[n][1] == 3, e.issues)
                        self.assertIn("do not fit", str(e.issues))
                        continue
                    with tempfile.TemporaryDirectory() as work:
                        pairs = []
                        MenuBuilder(p, work).layout(p.menu("chapters"), pairs)
                    self.assertEqual(pairs, [])

    def test_out_of_range(self):
        for bad in (0, 13, 6.5, "6"):
            with self.subTest(bad=bad), self.assertRaises(ProjectError):
                build(chaptered(chapters_per_page=bad))


class TestSizes(unittest.TestCase):

    def test_used(self):
        p = build(chaptered(label_size=30, nav_size=20, heading_size=40, margin=20))
        m = p.menu("chapters")
        ch = [b for b in m.buttons if b.thumb]
        self.assertEqual({b.size for b in ch}, {30})
        self.assertEqual({b.size for b in m.buttons if not b.thumb}, {20})
        # (the columns between the margins, each picture in the middle of
        # its column, the heading and BACK lined up with the first; §197)
        self.assertEqual(ch[0].thumb.x, 63)
        self.assertEqual(ch[2].thumb.x + ch[2].thumb.w, 720 - 63)
        self.assertEqual(next(b for b in m.buttons if b.id == "back").x, 63)
        self.assertEqual((m.texts[0].x, m.texts[0].size), (63, 40))
        self.assertIn("auto_chapter_menu.margin: 20", " ".join(p.warnings))
        # (a taller label or heading moves the pictures, never onto the label)
        self.assertGreater(ch[0].thumb.y, 90)
        self.assertGreaterEqual(ch[3].thumb.y, ch[0].y + 30)

    def test_out_of_range(self):
        # (sizes 2 or more and a margin 0 or more: their only ceiling is
        # the fit, a layout that leaves the pictures too small; §310)
        for key, bad in (("label_size", 1), ("label_size", 200), ("nav_size", 1),
                         ("nav_size", 200), ("heading_size", 1), ("heading_size", 300),
                         ("margin", -1), ("margin", 400)):
            with self.subTest(key=key, bad=bad), self.assertRaises(ProjectError):
                build(chaptered(**{key: bad}))

    def test_too_tight(self):
        # twelve a page with the biggest labels and heading does not fit
        with self.assertRaises(ProjectError) as cm:
            build(chaptered(chapters_per_page=12, label_size=40, heading_size=60))
        self.assertIn("do not fit", str(cm.exception.issues))

    def test_schema_copies_agree(self):
        import json
        import os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "schema", "project.schema.json"), encoding="utf-8") as f:
            a = json.load(f)
        props = a["$defs"]["chapter_menu"]["properties"]
        for key in ("chapters_per_page", "label_size", "nav_size", "heading_size", "margin"):
            self.assertIn(key, props)


if __name__ == "__main__":
    unittest.main()
