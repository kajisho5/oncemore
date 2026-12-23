"""What a DVD's menus and scripts do, in the commands that are written on it (DECISIONS §533)."""
import os
import unittest

from .engine20 import Case


class TestDVD(Case):
    def built(self, **project):
        """The commands (navigation.xml) of a DVD of these, built."""
        d = self.folder({"version": 1, "disc": {"label": "KEYS", "format": "dvd", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:m"}, **project})
        self.video(os.path.join(d, "a.mp4"), rate="30000/1001")
        self.cli("build", d, "-o", os.path.join(d, "out"), "--fast", "--keep-work")
        with open(os.path.join(d, "out", ".work", "navigation.xml"), encoding="utf-8") as f:
            return f.read()

    def test_a_script_of_if_and_else_beside_buttons(self):
        # (the README's: it was refused when everything was encoded, "needs post commands that leave the chain")
        self.built(scripts={"s": "$n += 1; if ($n >= 2) { $n = 0; play title:u; } else play menu:m;"},
                   menus=[{"id": "m", "loop": 2, "end_action": "commands:s", "buttons": [{"id": "a", "label": "GO", "x": 100, "y": 200, "action": "commands:s"}]}],
                   titles=[{"id": "t", "source": "a.mp4", "end_action": "commands:s", "buttons": [{"id": "b", "x": 100, "y": 300, "width": 200, "height": 60, "start": 0, "action": "commands:s"}]},
                           {"id": "u", "source": "a.mp4"}])

    def test_a_menu_that_remembers_nothing_opens_on_its_first_button(self):
        two = [{"id": i, "label": i, "x": 100, "y": 100 * (k + 1), "action": "title:t"} for k, i in enumerate("ab")]
        said = self.built(menus=[{"id": "m", "remember_button": False, "buttons": two}, {"id": "n", "buttons": two}], titles=[{"id": "t", "source": "a.mp4"}])
        self.assertIn("button = 1024;", said)


if __name__ == "__main__":
    unittest.main()
