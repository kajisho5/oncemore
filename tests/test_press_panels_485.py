"""What is seen in the app does something when it is pressed (DECISIONS §485): the panels, each thing
drawn pressed with a real mouse (tests/press_all.py)."""
import unittest

from tests import press_all


@unittest.skipUnless(press_all.READY, "needs playwright and ffmpeg")
class TestPanelsPressed(press_all.Pressed, unittest.TestCase):
    def test_panels(self):
        self.every("build", "library", "menus")

    def test_lists(self):
        self.every("timelines", "assistant", "untitled")

    def test_beginning(self):
        self.every("start", "quick")


if __name__ == "__main__":
    unittest.main()
