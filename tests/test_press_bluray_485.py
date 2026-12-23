"""What is seen in the app does something when it is pressed (DECISIONS §485): a Blu-ray project, whose
panels are not a DVD's, each thing drawn pressed with a real mouse (tests/press_all.py)."""
import unittest

from tests import press_all


@unittest.skipUnless(press_all.READY, "needs playwright and ffmpeg")
class TestABlurayPressed(press_all.Pressed, unittest.TestCase):
    FMT = "bluray"

    def test_menus(self):
        self.every("main", "pop", "thumb")

    def test_titles(self):
        self.every("t1", "t4")

    def test_the_rest(self):
        self.every("disc", "flow", "build", "simpop")


if __name__ == "__main__":
    unittest.main()
