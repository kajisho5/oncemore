"""What is seen in the app does something when it is pressed (DECISIONS §485): the titles, the disc,
the flowchart and the Simulator, each thing drawn pressed with a real mouse (tests/press_all.py)."""
import unittest

from tests import press_all, test_gui


@unittest.skipUnless(press_all.READY, "needs playwright and ffmpeg")
class TestTitlesPressed(press_all.Pressed, unittest.TestCase):
    @unittest.skipUnless(test_gui.ENGINE, "in 2.0 only")
    def test_what_is_over_a_title_and_the_crop(self):
        self.every("over", "overpic", "crop")

    @unittest.skipUnless(test_gui.ENGINE, "in 2.0 only")
    def test_a_song_and_a_voice(self):
        self.every("music", "voice")

    def test_titles(self):
        self.every("t1", "t2")

    def test_pictures_and_buttons_over_a_title(self):
        self.every("t3", "t4")

    def test_disc_and_lists(self):
        self.every("disc", "best", "chmenu", "second")

    def test_flowchart_and_simulator(self):
        self.every("flow", "sim")


if __name__ == "__main__":
    unittest.main()
