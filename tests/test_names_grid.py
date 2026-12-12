"""A menu of names: names a page and columns (DECISIONS §164)."""

import copy
import itertools
import tempfile
import unittest

from oncemore import silencechapters as sc
from oncemore.errors import OncemoreError
from oncemore.project import STANDARDS, build_project
from oncemore.scaffold import sample_project

SCREENS = [("NTSC", "16:9"), ("NTSC", "4:3"), ("PAL", "16:9"), ("PAL", "4:3")]


def grids():
    for per_page in range(2, 25, 2):
        for columns in (1, 2, 3):
            if -(-per_page // columns) <= sc.MAX_ROWS:
                yield per_page, columns


def names(n):
    return [f"Dance team number {i} from the north side" for i in range(1, n + 1)]


class TestGrid(unittest.TestCase):

    def test_default_is_twelve_in_two(self):
        # (inside the title-safe area since §197: 1.5.4's page was pitch 320,
        # col_w 300 and size 24 from x 60)
        self.assertEqual(sc.grid(12, 2), {"rows": 6, "dy": 46, "size": 23, "pitch": 286,
                                          "col_w": 266})
        for std, asp in SCREENS:
            h = STANDARDS[std][1]
            self.assertEqual(sc.menu("p", "t1", names(30), "S", h, asp),
                             sc.menu("p", "t1", names(30), "S", h, asp,
                                     options={"per_page": "12", "columns": 2}))

    def test_route_and_fit(self):
        """Every grid on every screen: each name on its page once, in its
        column and row; the remote's keys go to buttons on the page, down
        and up round each column through the buttons under it, left and
        right to the next column; every label fits its column."""
        for per_page, columns in grids():
            g = sc.grid(per_page, columns)
            for std, asp in SCREENS:
                h = STANDARDS[std][1]
                a, b = (int(x) for x in asp.split(":"))
                squeeze = 720 / (h * a / b)
                n = 2 * per_page + 1                 # (a short last page too)
                with self.subTest(per_page=per_page, columns=columns, std=std, asp=asp):
                    pages = sc.menu("p", "t1", names(n), "S", h, asp,
                                    options={"per_page": per_page, "columns": columns})
                    self.assertEqual(len(pages), 3)
                    seen = []
                    for page in pages:
                        ids = {x["id"] for x in page["buttons"]}
                        acts = [x for x in page["buttons"] if x["id"].startswith("act")]
                        self.assertLessEqual(len(page["buttons"]), 36)
                        seen += [x["id"] for x in acts]
                        for slot, x in enumerate(acts):
                            col, row = divmod(slot, g["rows"])
                            self.assertEqual(x["x"], sc.LEFT + col * g["pitch"])
                            self.assertEqual(x["y"], round(sc.ROWS_TOP * h / 480)
                                             + row * sc.grid(per_page, columns, h / 480)["dy"])
                            self.assertEqual(x["size"], g["size"])
                            self.assertLessEqual(
                                sc._width(x["label"], x["size"], squeeze), g["col_w"] + 1e-6)
                            for key, to in x["nav"].items():
                                self.assertIn(to, ids, (x["id"], key))
                            if row + 1 < g["rows"] and slot + 1 < len(acts):
                                self.assertEqual(x["nav"]["down"], acts[slot + 1]["id"])
                                self.assertEqual(acts[slot + 1]["nav"]["up"], x["id"])
                            if slot + g["rows"] < len(acts):
                                self.assertEqual(x["nav"]["right"],
                                                 acts[slot + g["rows"]]["id"])
                        for x in page["buttons"]:
                            for to in (x.get("nav") or {}).values():
                                self.assertIn(to, ids)
                    self.assertEqual(seen, [f"act{i}" for i in range(1, n + 1)])

    def test_laid_out_apart(self):
        """The tightest and widest grids, laid out as a build lays them out."""
        from oncemore.menu import MenuBuilder
        # (names with both "l" and "y" are the tallest: at ten and eleven
        # rows they reached the next row; DECISIONS §171)
        for per_page, columns in ((24, 3), (22, 2), (20, 2), (10, 1), (2, 1), (24, 3)):
            for (std, asp), tall in itertools.product((("NTSC", "16:9"), ("PAL", "4:3")),
                                                      (False, True)):
                with self.subTest(per_page=per_page, columns=columns, std=std, tall=tall):
                    d = sample_project()
                    d["disc"].update(standard=std, aspect=asp)
                    ns = ([f"Holly jumps by {i}" for i in range(per_page)] if tall
                          else names(per_page))
                    sc.apply(d, "t1", {"chapters": [i * 10.0 for i in range(per_page)],
                                       "names": ns},
                             options={"per_page": per_page, "columns": columns})
                    p = build_project(d, "/v/p.json", check_files=False)
                    with tempfile.TemporaryDirectory() as work:
                        pairs = []
                        MenuBuilder(p, work).layout(p.menu("program"), pairs)
                    self.assertEqual(pairs, [])

    def test_written_again_with_another_grid(self):
        d = sample_project()
        r = {"chapters": [i * 10.0 for i in range(30)], "names": names(30)}
        sc.apply(d, "t1", copy.deepcopy(r))
        self.assertEqual([m["id"] for m in d["menus"] if sc.is_page(m["id"], "program")],
                         ["program", "program-2", "program-3"])
        sc.apply(d, "t1", copy.deepcopy(r), options={"per_page": 24, "columns": 3})
        self.assertEqual([m["id"] for m in d["menus"] if sc.is_page(m["id"], "program")],
                         ["program", "program-2"])
        build_project(d, "/v/p.json", check_files=False)

    def test_refused(self):
        # (an odd number is one since §180: 1 is the least it is not)
        for bad in ({"per_page": 1}, {"per_page": 0}, {"per_page": 26}, {"per_page": "x"},
                    {"columns": 0}, {"columns": 4}, {"columns": True},
                    {"per_page": 24, "columns": 1}, {"per_page": 12, "columns": 1}):
            with self.subTest(bad=bad), self.assertRaises(OncemoreError):
                sc.menu_options(bad)
        # (a list has at most 50 pages since §180, 99 names at 2 a page:
        # 101 names at 2 are 51)
        with self.assertRaises(OncemoreError) as cm:
            sc.menu("p", "t1", names(101), "S", options={"per_page": 2})
        self.assertIn("at most 50", cm.exception.message)
        self.assertIn("At least 3 a page", cm.exception.hint)
        self.assertEqual(len(sc.menu("p", "t1", names(37), "S", options={"per_page": 2})), 19)
        self.assertEqual(len(sc.menu("p", "t1", names(99), "S", options={"per_page": 10})), 10)
        self.assertEqual(len(sc.menu("p", "t1", names(99), "S", options={"per_page": 12})), 9)


if __name__ == "__main__":
    unittest.main()
