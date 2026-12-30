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
        if any(t.get("angles") for t in titles):
            self.video(os.path.join(d, "b.mp4"), seconds=9, picture="testsrc2", size="640x360", rate="30000/1001")
        self.ffmpeg("-f", "lavfi", "-i", "sine=500:duration=2", os.path.join(d, "tune.wav"))
        self.cli("build", d, "-o", os.path.join(d, "out"), "--fast")
        return os.path.join(d, "out")

    def test_ac3_opening_survives_playlist_playback(self):
        # The first sound packet carries several AC-3 frames. A player
        # discards all of them if their packet precedes the playlist (#489).
        out = self.disc([], [{"id": "a", "source": "a.mp4", "angles": ["b.mp4"]}], first="title:a")
        with bluray_sim.Disc(LIBBLURAY, out) as disc:
            for angle in (0, 1):
                data, current, _, _ = disc.read_angle(1, angle, units=350)
                self.assertEqual(current, angle)
                path = os.path.join(os.path.dirname(out), f"angle{angle}.m2ts")
                with open(path, "wb") as f:
                    f.write(data)
                streams = self.probe(path)["streams"]
                video, audio = (next(s for s in streams if s["codec_type"] == kind) for kind in ("video", "audio"))
                self.assertEqual(audio["codec_name"], "ac3")
                self.assertEqual(audio["start_pts"], video["start_pts"])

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


class TestSaid(Case):
    def test_what_a_blu_rays_button_cannot_do(self):
        buttons = [{"id": i, "label": i, "x": 100, "y": 100 + 60 * k, "action": a}
                   for k, (i, a) in enumerate((("s", "stop"), ("r", "resume"), ("u", "subtitle:off"), ("a", "title:a")))]
        p = {"version": 1, "disc": {"label": "SAID", "format": "bluray", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:main"},
             "menus": [{"id": "main", "buttons": buttons}, {"id": "pop", "buttons": [{**b, "id": "p" + b["id"]} for b in buttons]}],
             "titles": [{"id": "a", "source": "a.mp4", "remote_menu": "pop", "subtitles": [{"file": "a.srt", "lang": "en"}]}]}
        d = self.folder(p)
        self.video(os.path.join(d, "a.mp4"))
        with open(os.path.join(d, "a.srt"), "w", encoding="utf-8") as f:
            f.write("1\n00:00:00,000 --> 00:00:01,000\nHello\n")
        said = self.cli("validate", d)
        said = said.stdout + said.stderr
        for text, there in (("menu 'main', button 's': stop does nothing", 1), ("menu 'main', button 'r': resume does nothing", 1),
                            ("menu 'main', button 'u': subtitle:off alone has no effect", 1), ("menu 'pop', button 'ps': stop does nothing", 1),
                            ("button 'pr'", 0), ("button 'pu'", 0), ("button 'a'", 0)):
            self.assertEqual(said.count(text), there, (text, said))
        p["disc"]["format"] = "dvd"
        p["titles"][0].pop("remote_menu")
        self.write(d, p)
        self.assertNotIn("does nothing", self.cli("validate", d).stdout)

    def test_a_menu_over_the_picture_is_called_that(self):
        """§535: on a Blu-ray the Menu key's menu lies over the video; on a DVD the key leaves it."""
        for fmt, words in (("bluray", "Over the picture (pop-up menu): "), ("dvd", "Menu: ")):
            with self.subTest(fmt):
                d = self.folder({"version": 1, "disc": {"label": "KEY", "format": fmt, "standard": "NTSC", "aspect": "16:9"},
                                 "menus": [{"id": "main", "buttons": [{"id": "a", "label": "PLAY", "x": 100, "y": 100, "action": "title:a"}]}],
                                 "titles": [{"id": "a", "source": "a.mp4"}]})
                self.video(os.path.join(d, "a.mp4"))
                with self.page(self.serve(d)) as page:
                    page.click(".nav-item[data-view=title][data-id=a]")
                    choices = page.locator("select[data-k=remote_menu] option").all_text_contents()
                    self.assertEqual(choices[0], "The menu the disc starts with")
                    self.assertTrue(choices[1].startswith(words), choices)


if __name__ == "__main__":
    unittest.main()
