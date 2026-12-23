"""Blu-ray discs played with a remote control in the hand (DECISIONS §519): each is made by the app's engine
and played in libbluray, the library of VLC, with the keys a person presses. The Python engine's discs always, the
Rust engine's too where one is named (ONCEMORE_RUST_BIN)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from oncemore._vendor.bdmvkit import m2ts
from oncemore.bluray import IG_PID

from .helpers import ROOT
from .test_bluray import LIBBLURAY, bluray_sim, ffmpeg_has_x264

RUST = os.environ.get("ONCEMORE_RUST_BIN")


def video(path, seconds, tone=440):
    subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y",
                    "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=30000/1001:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency={tone}:sample_rate=48000:duration={seconds}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", path], check=True)


def button(k, action, **more):
    """Button number k (0 the first) of a menu, one under the other."""
    return {"id": f"b{k}", "label": f"BUTTON {k + 1}", "x": 100, "y": 100 + 60 * k, "size": 24, "action": action, **more}


def compositions(path):
    """[(the packet it begins in, its state)] of the button sets in a clip: 0x80 the first, 0x40 the same buttons once
    more, for a player that comes in there."""
    with open(path, "rb") as f:
        data = f.read()
    out = []
    for i in range(0, len(data), 192):
        p = data[i + 4:i + 192]
        if (p[1] & 0x5F, p[2]) == (0x40 | IG_PID >> 8, IG_PID & 0xFF):
            pes = p[4 + (1 + p[4] if p[3] & 0x20 else 0):]
            segment = pes[9 + pes[8]:]
            if segment[0] == 0x18:
                out.append((i // 192, segment[10]))
    return out


@unittest.skipUnless(ffmpeg_has_x264() and LIBBLURAY,
                     "needs ffmpeg with libx264 and libbluray")
class Remote(unittest.TestCase):
    """One disc for a class, `project` its menus and titles (a.mp4 of 4 s, b.mp4 of 3 s, music.wav of 20 s)."""

    project = None
    engine = [sys.executable, "-m", "oncemore"]

    @classmethod
    def setUpClass(cls):
        if cls.project is None:
            raise unittest.SkipTest("only what the others share")
        from oncemore.tools import has_drawtext
        if not has_drawtext():
            raise unittest.SkipTest("ffmpeg without drawtext")
        cls.tmp = d = tempfile.mkdtemp(prefix="oncemore-remote-")
        cls.addClassCleanup(shutil.rmtree, d, True)
        video(os.path.join(d, "a.mp4"), 4)
        video(os.path.join(d, "b.mp4"), 3, 660)
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=frequency=330:sample_rate=48000:duration=20", os.path.join(d, "music.wav")], check=True)
        cls.files(d)
        with open(os.path.join(d, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, **cls.project,
                       "disc": {"label": "REMOTE", "standard": "NTSC", "aspect": "16:9", "format": "bluray",
                                "bluray": {"video": "720"}, **cls.project.get("disc", {})}}, f)
        cls.out = os.path.join(d, "out")
        r = subprocess.run(cls.engine + ["build", d, "-o", cls.out, "--fast"], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(r.stderr + r.stdout)
        cls.said = r.stdout + r.stderr

    @classmethod
    def files(cls, folder):
        """More files the project needs."""

    def player(self):
        p = bluray_sim.Player(LIBBLURAY, self.out)
        self.addCleanup(p.close)
        return p


def with_rust(cls):
    """`cls` and the same tests on the disc the Rust engine makes, where one is named."""
    if RUST:
        name = cls.__name__ + "Rust"
        made = type(name, (cls,), {"engine": [os.path.abspath(RUST), "cli"], "__module__": cls.__module__})
        setattr(sys.modules[cls.__module__], name, made)
    return cls


@with_rust
class TestMenusThatRepeat(Remote):
    """A menu that plays again from a loop point, or from the end of its fade-in, has its buttons each time (D1)."""

    # titles: a 1, main 2, then the menus below 3 to 5
    project = {
        "disc": {"first_play": "menu:main"},
        "titles": [{"id": "a", "source": "a.mp4"}],
        "menus": [
            {"id": "main", "buttons": [button(0, "menu:round"), button(1, "menu:faded"), button(2, "menu:counted")]},
            {"id": "round", "audio": "music.wav", "duration": 3, "loop_point": 1.2, "buttons": [
                button(0, "menu:main"), button(1, "title:a"), button(2, "menu:main")]},
            {"id": "faded", "audio": "music.wav", "duration": 2, "fade_in": 1, "buttons_at_loop": True, "buttons": [
                button(0, "menu:main"), button(1, "title:a")]},
            {"id": "counted", "audio": "music.wav", "duration": 2, "fade_in": 0.5, "loop": 5, "end_action": "menu:main",
             "buttons": [button(0, "menu:main"), button(1, "title:a")]}]}

    def opened(self, k):
        """A player in the menu that button k of the main menu opens, once its buttons are drawn, and where the first is."""
        p = self.player()
        self.assertTrue(p.menu(2))
        p.press(str(k + 1), "enter")
        self.assertTrue(p.menu(3 + k), "the menu's buttons are not drawn")
        return p, p.lit

    def test_the_arrows_and_enter_work_after_every_repeat(self):
        for k in range(3):
            with self.subTest(menu=self.project["menus"][1 + k]["id"]):
                p, first = self.opened(k)
                self.assertTrue(p.rounds(3))
                self.assertEqual(p.lit, first, "nothing is drawn any more")
                p.press("down")
                self.assertEqual((p.lit[0], p.lit[1] - first[1]), (first[0], 90), "DOWN does not move the light")
                p.press("enter")
                self.assertTrue(p.until(lambda: p.title == 1), "the second button does not play the title")

    def test_the_menu_that_ends_still_does(self):
        p, first = self.opened(2)
        self.assertTrue(p.rounds(4))
        self.assertEqual((p.title, p.lit), (5, first))
        self.assertTrue(p.menu(2), "it does not go on to the main menu")

    def test_the_lit_button_stays_through_the_loop_point(self):
        p, first = self.opened(0)
        p.press("down")
        second = p.lit
        self.assertNotEqual(second, first)
        # (past the loop point of the first round, and then of four more)
        for _ in range(4):
            self.assertTrue(p.rounds(1))
            self.assertEqual(p.lit, second)

    def test_the_buttons_lie_behind_the_key_frame_a_repeat_begins_at(self):
        # (read from the disc: what a player that is not libbluray is given too)
        for number, menu in enumerate(self.project["menus"][1:], 3):
            path = os.path.join(self.out, "BDMV", "STREAM", f"{number:05d}.m2ts")
            scan = m2ts.scan_m2ts(path)
            loop = scan.first_pts + 90000 * (menu.get("loop_point") or menu["fade_in"])
            key = min(scan.entries, key=lambda e: abs(e[0] - loop))[1]
            sets = compositions(path)
            with self.subTest(menu=menu["id"]):
                self.assertGreater(sets[-1][0], key)
                # (shown from the start and again at the loop point, or there only)
                self.assertEqual([state for _, state in sets], [0x80] if menu.get("buttons_at_loop") else [0x80, 0x40])


if __name__ == "__main__":
    unittest.main()
