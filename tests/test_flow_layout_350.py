"""The Flowchart's boxes moved by hand (issue #248, DECISIONS §350): Alt-drag
moves a box and the project keeps where it went (flowchart.positions), one
step of Undo; a plain drag still links; a renamed title keeps its place (and
so do the chapter menus named after it); Reset layout places every box
automatically again. The key is optional in both schemas.
"""

import json
import os
import re
import shutil
import tempfile
import unittest

from oncemore import schemalite
from oncemore.project import load_schema

from . import pagekeys
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestFlowLayoutSchema(unittest.TestCase):
    def test_both_schemas(self):
        with open(os.path.join(ROOT, "schema", "project.schema.json"), encoding="utf-8") as f:
            a = f.read()
        with open(os.path.join(ROOT, "oncemore", "project.schema.json"), encoding="utf-8") as f:
            self.assertEqual(a, f.read())
        self.assertIn("flowchart", json.loads(a)["properties"])

    def test_positions(self):
        schema = load_schema()
        with open(os.path.join(ROOT, "examples", "basic", "project.oncemore.json"), encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(schemalite.validate(d, schema), [])        # (without it, as before)
        d["flowchart"] = {"positions": {"fp": [0, 0], "menu:main": [300, 40], "title:t1": [24, 400],
                                        "playlist:p": [1, 2], "playall": [5, 5], "lastmenu": [9, 9]}}
        self.assertEqual(schemalite.validate(d, schema), [])
        for bad in ({"positions": {"title:t1": [1.5, 2]}}, {"positions": {"title:t1": [-1, 2]}},
                    {"positions": {"title:t1": [1]}}, {"positions": {"chapter:t1:2": [1, 2]}},
                    {"positions": {}, "zoom": 2}):
            d["flowchart"] = bad
            self.assertNotEqual(schemalite.validate(d, schema), [], bad)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestFlowLayout(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-flowpos-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        d = self.project()
        d["titles"][1]["auto_chapter_menu"] = True          # (a chapter menu named after t2)
        with open(os.path.join(self.dir, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)

    def project(self):
        with open(os.path.join(self.dir, "project.oncemore.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_move_undo_rename_reset(self):
        with sync_playwright() as p:
            from .test_gui import TestGuiBrowser
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1800, "height": 1000}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=flow]", timeout=120000)

            def until(test, what):
                for _ in range(600):
                    if test(self.project()):
                        return
                    page.wait_for_timeout(50)
                raise AssertionError(what)

            def node(nid):
                loc = page.locator(f"#flow g.node[data-node='{nid}']")
                loc.wait_for(timeout=60000)
                return loc

            def at(nid):
                m = re.match(r"translate\((-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)\)", node(nid).get_attribute("transform"))
                return [round(float(m[1])), round(float(m[2]))]

            def drag(nid, dx, dy, alt=True):
                node(nid).locator("rect").first.scroll_into_view_if_needed()
                b = node(nid).locator("rect").first.bounding_box()
                x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
                if alt:
                    page.keyboard.down("Alt")
                page.mouse.move(x, y)
                page.mouse.down()
                for k in range(1, 11):
                    page.mouse.move(x + dx * k / 10, y + dy * k / 10)
                page.mouse.up()
                if alt:
                    page.keyboard.up("Alt")

            def redrawn(nid, want):
                for _ in range(200):
                    try:
                        if at(nid) == want:
                            return
                    except Exception:      # (drawn again in between)
                        pass
                    page.wait_for_timeout(50)
                raise AssertionError(f"{nid} not at {want}")

            self.assertTrue(page.locator("#flow-reset").is_disabled())
            auto = at("title:t2")
            before = self.project()
            # Alt-drag: the box moves, the project keeps where; no link changes
            drag("title:t2", 150, 90)
            until(lambda d: (d.get("flowchart") or {}).get("positions", {}).get("title:t2") == [auto[0] + 150, auto[1] + 90], "moved")
            after = self.project()
            for k in ("disc", "titles", "menus"):
                self.assertEqual(after[k], before[k], k)
            redrawn("title:t2", [auto[0] + 150, auto[1] + 90])
            self.assertTrue(page.locator("#flow-reset").is_enabled())
            # one step of Undo puts it back
            page.locator("#flow").click(position={"x": 5, "y": 5})
            page.keyboard.press(f"{pagekeys.mod(page)}+z")
            until(lambda d: "title:t2" not in (d.get("flowchart") or {}).get("positions", {}), "undone")
            redrawn("title:t2", auto)
            # moved again, and the chapter menu named after t2 too
            drag("title:t2", 150, 90)
            until(lambda d: "title:t2" in (d.get("flowchart") or {}).get("positions", {}), "moved again")
            redrawn("title:t2", [auto[0] + 150, auto[1] + 90])
            cm = at("menu:chapters_t2")
            drag("menu:chapters_t2", 260, -40)
            until(lambda d: len(d.get("flowchart", {}).get("positions", {})) == 2, "two moved")
            pos = self.project()["flowchart"]["positions"]
            self.assertEqual(pos["menu:chapters_t2"], [cm[0] + 260, cm[1] - 40])
            # renamed: the title and its chapter menu keep their places
            node("title:t2").click()
            page.fill("#ti-id", "film")
            page.press("#ti-id", "Enter")
            until(lambda d: "title:film" in d.get("flowchart", {}).get("positions", {}), "renamed")
            moved = self.project()["flowchart"]["positions"]
            self.assertEqual(moved, {"title:film": pos["title:t2"], "menu:chapters_film": pos["menu:chapters_t2"]})
            page.click(".nav-item[data-view=flow]")
            redrawn("title:film", pos["title:t2"])
            redrawn("menu:chapters_film", pos["menu:chapters_t2"])
            # Reset layout: every box placed automatically again
            page.click("#flow-reset")
            until(lambda d: "flowchart" not in d, "reset")
            redrawn("title:film", auto)
            browser.close()
        self.assertEqual(errors, [])

    def test_plain_drag_links(self):
        with sync_playwright() as p:
            from .test_gui import TestGuiBrowser
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1800, "height": 1000}, locale="en-US")
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=flow]", timeout=120000)
            src = page.locator("#flow g.node[data-node='title:t1'] rect").first
            src.wait_for(timeout=60000)
            a = src.bounding_box()
            b = page.locator("#flow g.node[data-node='title:t2'] rect").first.bounding_box()
            page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
            page.mouse.down()
            for k in range(1, 11):
                page.mouse.move(a["x"] + a["width"] / 2 + (b["x"] - a["x"]) * k / 10,
                                a["y"] + a["height"] / 2 + (b["y"] - a["y"]) * k / 10)
            page.mouse.up()
            for _ in range(200):
                d = self.project()
                if d["titles"][0]["end_action"] == "title:t2":
                    break
                page.wait_for_timeout(50)
            self.assertEqual(d["titles"][0]["end_action"], "title:t2")
            self.assertNotIn("flowchart", d)
            browser.close()


if __name__ == "__main__":
    unittest.main()
