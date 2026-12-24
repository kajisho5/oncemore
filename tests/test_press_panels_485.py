"""What is seen in the app does something when it is pressed (DECISIONS §485): the panels, each thing
drawn pressed with a real mouse (tests/press_all.py)."""
import re
import unittest

from tests import press_all, test_gui


@unittest.skipUnless(press_all.READY, "needs playwright and ffmpeg")
class TestPanelsPressed(press_all.Pressed, unittest.TestCase):
    def test_panels(self):
        self.every("build", "library", "menus")

    def test_lists(self):
        self.every("timelines", "assistant", "untitled")

    def test_beginning(self):
        self.every("start", "quick")

    def test_what_has_moved_is_found_again(self):
        # the guides hidden when the view is looked at, and there when it is pressed: the stage's parts stand three places further on
        with press_all.sync_playwright() as p:
            browser, q = self.presser(p)
            js = press_all.VIEWS["menus"]
            q.there = None
            q.fresh(js, 500, True)
            q.page.evaluate("() => { S.showSafe = false; S.showGuides = false; renderAll(); }")
            seen = q.page.evaluate(press_all.SEEN, [press_all.QUIET, press_all.EVERYWHERE])
            chapters = next(i for i in seen if i["words"] == "CHAPTERS")
            q.fresh(js, 500, True)
            self.assertNotEqual(q.page.evaluate("(path) => document.querySelector(path).textContent.trim()", chapters["path"]), "CHAPTERS")
            self.assertTrue(q.press(chapters, True, 800))
            self.assertEqual(q.page.evaluate("() => P().menus.find((m) => m.id === S.sel.id).buttons[S.element.i].label"), "CHAPTERS")
            browser.close()

    def test_what_a_view_shows_goes_back(self):
        app = test_gui.TestDesignSystem().read("app.js")
        switches = set(re.findall(r"\bS\.(show[A-Z]\w*|snap|spView) = ", app)) | set(re.findall(r'\btoggle\("(\w+)"\)', app))
        self.assertIn("showGuides", switches)
        self.assertEqual({x for x in switches if f"S.{x} = " not in press_all.FRESH}, set(), "put it back in FRESH (tests/press_all.py)")


if __name__ == "__main__":
    unittest.main()
