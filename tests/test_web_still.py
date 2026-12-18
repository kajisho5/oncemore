"""The web version holds a `still` menu as the DVD does (DECISIONS §221).

What web.py tells the player about a still menu (`still`, and with a loop
count `hold` and, for a menu with no video, `clip`), a sample disc built
for the web with a still main menu, and its player in a browser: a menu
with a video plays once and holds, with a loop count it holds for its
length each play and then follows its end action, and a held picture that
times out waits for the disc's clip and hold each play.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import tools, web
from oncemore.menu import STILL_SECONDS
from oncemore.project import build_project
from oncemore.scaffold import sample_project

from .helpers import run_cli
from .test_web import BUILD_OK, PLAYWRIGHT

if PLAYWRIGHT:
    from playwright.sync_api import sync_playwright


def _project(**main):
    d = sample_project()
    d["menus"][0].update(main)
    return build_project(d, "/virtual/p.json", check_files=False)


class TestStillKeys(unittest.TestCase):
    def test_no_still_no_keys(self):
        """A menu without `still` gets nothing new (its entry is 1.6.12's)."""
        m = _project(loop=2, duration=3).menus[0]
        self.assertEqual(web.still_keys(m, 3.0, False), {})

    def test_still_until_the_viewer_acts(self):
        m = _project(still=True, audio="media/tone.wav").menus[0]
        self.assertEqual(web.still_keys(m, 3.0, True), {"still": True})

    def test_still_with_a_loop_count(self):
        # a menu with a video: its hold is its length, rounded, as on a DVD
        m = _project(still=True, audio="media/tone.wav", loop=2).menus[0]
        self.assertEqual(web.still_keys(m, 3.4, True), {"still": True, "hold": 3})
        # a held picture: the disc plays its one-second clip, then holds
        m = _project(still=True, loop=2, duration=6).menus[0]
        self.assertEqual(web.still_keys(m, 6.0, False),
                         {"still": True, "hold": 6, "clip": STILL_SECONDS})
        # a fade-in only (no video on the web): the disc plays its length first
        m = _project(still=True, loop=1, duration=4, fade_in=1).menus[0]
        self.assertEqual(web.still_keys(m, 4.0, False), {"still": True, "hold": 4, "clip": 4.0})

    def test_disc_data_carries_them(self):
        p = _project(still=True, loop=2, duration=6)
        menus = {m.id: dict({"buttons": [], "duration": 6.0},
                            **web.still_keys(m, 6.0, False)) for m in p.menus}
        data = web.disc_data(p, {t.id: {"src": ""} for t in p.titles}, menus,
                             {t.id: t.chapters for t in p.titles})
        main = data["menus"]["main"]
        self.assertEqual((main["still"], main["hold"], main["clip"], main["loop"]),
                         (True, 6, STILL_SECONDS, 2))
        self.assertNotIn("still", data["menus"]["chapters"])


@unittest.skipUnless(BUILD_OK, "needs ffmpeg with drawtext and libx264")
class TestBuiltStill(unittest.TestCase):
    """The sample disc, its main menu with music (a video on the web),
    `still` and two plays, built for the web."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-web-still-")
        rc, _, err = run_cli("init", "s", cwd=cls.tmp)
        assert rc == 0, err
        cls.dir = os.path.join(cls.tmp, "s")
        path = os.path.join(cls.dir, "project.oncemore.json")
        with open(path) as f:
            data = json.load(f)
        subprocess.run([tools.find("ffmpeg"), "-hide_banner", "-v", "error", "-y", "-f", "lavfi",
                        "-i", "sine=d=3:r=48000", os.path.join(cls.dir, "media", "tone.wav")],
                       check=True)
        data["menus"][0].update(audio="media/tone.wav", still=True, loop=2,
                                end_action="title:t2")
        with open(path, "w") as f:
            json.dump(data, f)
        cls.out = os.path.join(cls.tmp, "web")
        cls.rc, cls.stdout, cls.stderr = run_cli("build", cls.dir, "-o", cls.out, "--format",
                                                 "web", "--fast")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def disc(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)
        with open(os.path.join(self.out, "disc.js")) as f:
            return json.loads(f.read().split("=", 1)[1].rstrip().rstrip(";"))

    def test_disc_js(self):
        main = self.disc()["menus"]["main"]
        self.assertEqual((main["video"], main["still"], main["hold"], main["loop"]),
                         ("menus/main.mp4", True, 3, 2))
        self.assertNotIn("clip", main)
        self.assertNotIn("still", self.disc()["menus"]["chapters"])

    def browser(self, p):
        try:
            return p.chromium.launch()
        except Exception:
            from .test_gui import _chromium
            if not _chromium():
                self.skipTest("no Chromium for Playwright")
            return p.chromium.launch(executable_path=_chromium())

    def open(self, p, browser):
        """The player with a clock the test moves, and the menu video's
        play() counted (and not really played, so it never ends by itself)."""
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.clock.install()
        page.add_init_script("""
            window.menuPlays = 0;
            HTMLMediaElement.prototype.play = function () {
              if (this.id === 'menu-video') window.menuPlays += 1;
              return Promise.resolve();
            };""")
        page.goto("file://" + os.path.join(self.out, "index.html"))
        page.wait_for_function("window.oncemorePlayer && window.oncemorePlayer.state.domain === 'menu'")
        # install() leaves the clock running with real time, so a slow
        # machine could pass a hold between two steps: stop it here and move
        # it only by run_for (the 1.6.23 CI failure)
        page.clock.pause_at(page.evaluate("Date.now()") + 1)
        return page, errors

    def state(self, page):
        return page.evaluate("[window.oncemorePlayer.state.domain, window.oncemorePlayer.state.menu,"
                             " window.oncemorePlayer.state.title, window.menuPlays]")

    @staticmethod
    def ended(page):
        page.evaluate("document.getElementById('menu-video').dispatchEvent(new Event('ended'))")

    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_holds_until_the_viewer_acts(self):
        """No loop count: the video plays once and its last picture stays,
        the buttons working."""
        self.disc()
        with sync_playwright() as p:
            browser = self.browser(p)
            page, errors = self.open(p, browser)
            page.evaluate("(() => { const m = window.oncemorePlayer.disc.menus.main;"
                          " m.loop = null; delete m.hold; window.oncemorePlayer.press('menu'); })()")
            plays = self.state(page)[3]
            self.ended(page)
            page.clock.run_for(600_000)
            self.assertEqual(self.state(page), ["menu", "main", None, plays])
            page.evaluate("window.oncemorePlayer.press('enter')")      # PLAY ALL
            self.assertEqual(self.state(page)[:3], ["title", None, "t1"])
            browser.close()
        self.assertEqual(errors, [])

    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_holds_each_play_then_its_end_action(self):
        """loop 2: play, hold 3 s, play again, hold 3 s, then end_action."""
        self.disc()
        with sync_playwright() as p:
            browser = self.browser(p)
            page, errors = self.open(p, browser)
            plays = self.state(page)[3]
            self.ended(page)
            page.clock.run_for(2_900)
            self.assertEqual(self.state(page), ["menu", "main", None, plays])
            page.clock.run_for(200)
            self.assertEqual(self.state(page), ["menu", "main", None, plays + 1])
            self.ended(page)
            page.clock.run_for(2_900)
            self.assertEqual(self.state(page)[:2], ["menu", "main"])
            page.clock.run_for(200)
            self.assertEqual(self.state(page)[:3], ["title", None, "t2"])
            browser.close()
        self.assertEqual(errors, [])

    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_held_picture_times_out_as_the_disc(self):
        """A held picture (no video) with loop 2 and hold 3: the disc plays
        its one-second clip and holds 3 s each play, 8 s in all."""
        self.disc()
        with sync_playwright() as p:
            browser = self.browser(p)
            page, errors = self.open(p, browser)
            page.evaluate("(() => { const m = window.oncemorePlayer.disc.menus.main;"
                          " delete m.video; m.duration = 3; m.clip = 1;"
                          " window.oncemorePlayer.press('menu'); })()")
            self.assertTrue(page.evaluate("document.getElementById('menu-video').hidden"))
            page.clock.run_for(7_900)
            self.assertEqual(self.state(page)[:2], ["menu", "main"])
            page.clock.run_for(200)
            self.assertEqual(self.state(page)[:3], ["title", None, "t2"])
            browser.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
