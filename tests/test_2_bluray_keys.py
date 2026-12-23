"""What a Blu-ray's menus do on the disc, tried on it with libbluray (DECISIONS §533)."""
import os
import unittest

from . import bluray_sim
from .engine20 import Case

LIBBLURAY = bluray_sim.load_library()


@unittest.skipUnless(LIBBLURAY, "needs libbluray")
class TestBluRay(Case):
    def disc(self, menus, titles, first="menu:main"):
        """A disc of these, built; its folder."""
        d = self.folder({"version": 1, "disc": {"label": "KEYS", "format": "bluray", "standard": "NTSC", "aspect": "16:9", "first_play": first},
                         "menus": menus, "titles": titles})
        self.video(os.path.join(d, "a.mp4"), seconds=9, size="640x360", rate="30000/1001")
        self.ffmpeg("-f", "lavfi", "-i", "sine=500:duration=2", os.path.join(d, "tune.wav"))
        self.cli("build", d, "-o", os.path.join(d, "out"), "--fast")
        return os.path.join(d, "out")

    def test_a_pop_up_menu_comes_in_a_film_started_at_a_chapter(self):
        main = {"id": "main", "buttons": [{"id": "c", "label": "Chapter 3", "x": 100, "y": 300, "action": "chapter:a:3"}]}
        pop = {"id": "pop", "popup_shows": "all", "texts": [{"text": "SCENES", "x": 300, "y": 60, "size": 40}],
               "buttons": [{"id": "one", "label": "START", "x": 100, "y": 400, "action": "chapter:a:1"}]}
        out = self.disc([main, pop], [{"id": "a", "source": "a.mp4", "remote_menu": "pop", "chapters": [0, 3, 6]}])
        with bluray_sim.Player(LIBBLURAY, out) as p:
            self.assertTrue(p.until(lambda: p.lit is not None), "the menu")
            menu, p.draws = p.list, []
            p.press("enter")
            self.assertTrue(p.until(lambda: p.list != menu), "the film")
            for _ in range(200):                          # (into the film, before its next key frame)
                p.step()
            p.press("popup", reads=20)
            # (the heading, y 60 of 480, is about 135 of 1080)
            self.assertTrue(any(100 < d[2] < 180 for d in p.draws if d[0] == "draw"), p.draws)

    def test_the_chosen_button_stays_lit_when_the_menu_repeats(self):
        main = {"id": "main", "audio": "tune.wav", "buttons": [{"id": i, "label": i.upper(), "x": 100, "y": y, "action": "title:a"}
                                                                for i, y in (("play", 200), ("other", 280), ("back", 360))]}
        for default, lit in ((None, 200), ("back", 360)):
            with self.subTest(default=default):
                if default:
                    main["default_button"] = default
                out = self.disc([main], [{"id": "a", "source": "a.mp4"}])
                with bluray_sim.Player(LIBBLURAY, out) as p:
                    def at():                                                   # (a repeat draws them anew: a moment without)
                        self.assertTrue(p.until(lambda: p.lit is not None), "the menu")
                        return p.lit[1]
                    self.assertAlmostEqual(at(), lit * 2.25, delta=30)      # (opened on the button it opens on)
                    p.press("up" if default else "down", reads=20)
                    self.assertAlmostEqual(at(), 280 * 2.25, delta=30)
                    self.assertTrue(p.rounds(2))
                    self.assertAlmostEqual(at(), 280 * 2.25, delta=30)      # (and still there two rounds later)


if __name__ == "__main__":
    unittest.main()
