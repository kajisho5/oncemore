"""The 4K Blu-ray (2.0, experimental), what lies over and between its videos, and the Mac's encoder (DECISIONS §504)."""

import json
import os
import struct
import sys

from oncemore import tools
from tests.engine20 import main
from tests.test_2_uhd import HLG, PQ, SDR10, Disc

# An ffmpeg that has the Mac's encoder in its list, and makes what is asked of it with x265. FAULT: a key frame every ten
# seconds, whatever is asked
MAC = """#!{python}
import os, subprocess, sys
a, real = sys.argv[1:], {real!r}
if "-encoders" in a:
    print(subprocess.run([real, *a], capture_output=True, text=True).stdout + " V....D hevc_videotoolbox     HEVC (VideoToolbox)")
    sys.exit(0)
if "hevc_videotoolbox" in a:
    at = a.index("-allow_sw"); del a[at:at + 2]
    a[a.index("hevc_videotoolbox")] = "libx265"
    a[a.index("p010le")] = "yuv420p10le"
    a[a.index("-c:v") + 2:a.index("-c:v") + 2] = ["-preset", "ultrafast", "-x265-params", "log-level=error:level-idc=5.1:open-gop=0"]
    if os.environ.get("FAULT"):
        a[a.index("-g") + 1] = "240"
os.execv(real, [real, *a])
"""


# An ffmpeg that writes down what it is told
EAR = """#!{python}
import json, os, sys
with open({log!r}, "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
os.execv({real!r}, [{real!r}, *sys.argv[1:]])
"""


class More(Disc):
    def told(self, d, *command, **env):
        """What the encoders are told by a command that has nothing in the cache, but for the names of files"""
        own = self.folder()
        log, ear = os.path.join(own, "log"), os.path.join(own, "ffmpeg")
        with open(ear, "w") as f:
            f.write(EAR.format(python=sys.executable, log=log, real=tools.find("ffmpeg")))
        os.chmod(ear, 0o755)
        self._home = own
        done = self.events(command[0], d, *command[1:], "-o", os.path.join(own, "out"), ONCEMORE_FFMPEG=ear, **env)[-1]
        self.assertNotIn("error", done, done)
        with open(log) as f:
            all_ = [json.loads(line) for line in f]
        return [[x for x in a if not os.path.isabs(x)] for a in all_ if {"libx264", "libx265"} & set(a)]

    def segments(self, path, stream):
        """The segments (kind, bytes) of a stream of pictures over the video: subtitles (0x1200) or buttons (0x1400)"""
        with open(path, "rb") as f:
            data = f.read()
        pes, out = [], []
        for at in range(0, len(data) - 191, 192):
            p = data[at + 4:at + 192]
            if ((p[1] & 0x1f) << 8 | p[2]) != stream:
                continue
            body = p[4:] if not p[3] & 0x20 else p[5 + p[4]:]
            if p[1] & 0x40:
                pes.append(b"")
            pes[-1] += body
        for one in pes:
            one = one[9 + one[8]:]
            while len(one) >= 3:
                n = struct.unpack(">H", one[1:3])[0]
                out.append((one[0], one[3:3 + n]))
                one = one[3 + n:]
        return out

    def brightest(self, segments):
        """The highest luma of the opaque colours in their palettes"""
        return max(d[i + 1] for kind, d in segments if kind == 0x14 for i in range(2, len(d) - 4, 5) if d[i + 4] == 255)

    def test_over_an_hdr_film(self):
        """A film in HDR10 with written subtitles, picture subtitles and a pop-up menu: each is drawn at 1920x1080, as on a Blu-ray, white where a disc has it, and the
        film below keeps its brightness"""
        d = self.folder()
        self.flat(os.path.join(d, "pq.mkv"), 300, PQ, 1)
        self.ffmpeg("-f", "lavfi", "-i", "color=c=white:s=160x40,format=rgba,pad=200:60:20:10:black@0", "-frames:v", "1", os.path.join(d, "a.png"))
        with open(os.path.join(d, "s.srt"), "w") as f:
            f.write("1\n00:00:00,100 --> 00:00:00,900\nHello\n")
        with open(os.path.join(d, "p.txt"), "w") as f:
            f.write("1 00;00;00;03 00;00;00;20 a.png\n")
        self.write(d, self.project(
            [{"id": "a", "source": "pq.mkv", "subtitles": [{"file": "s.srt", "lang": "en"}, {"file": "p.txt", "lang": "ja"}], "remote_menu": "pop",
              "end_action": "menu:pop"}],
            menus=[{"id": "m", "buttons": [{"id": "p", "label": "Play", "x": 80, "y": 300, "action": "title:a"}]},
                   {"id": "pop", "popup_shows": "buttons", "buttons": [{"id": "r", "label": "Again", "x": 80, "y": 380, "color": "#ffffff", "action": "title:a"}]}]))
        self.build(d)
        film = next(p for p in self.streams(d) if self.coded(p)["color_transfer"] == "smpte2084")
        self.assertAlmostEqual(self.grey(film), 300, delta=3)
        for stream, kind in ((0x1200, 0x16), (0x1201, 0x16), (0x1400, 0x18)):
            with self.subTest(hex(stream)):
                got = self.segments(film, stream)
                sizes = {struct.unpack(">HH", s[:4]) for k, s in got if k == kind}
                self.assertEqual(sizes, {(1920, 1080)})
                self.assertGreaterEqual(self.brightest(got), 230)

    def test_a_button_s_transition(self):
        """The clip between a button and its title: 4K at the menu's rate, in the menu's colours, from a video of the other kind too"""
        d = self.folder()
        self.flat(os.path.join(d, "white.mkv"), 940, SDR10, 1)
        self.flat(os.path.join(d, "hlg.mkv"), 721, HLG, 1)
        self.flat(os.path.join(d, "a.mkv"), 300, SDR10, 1)
        menu = {"background_color": "#000000"}
        self.write(d, self.project([{"id": "a", "source": "a.mkv"}], menus=[
            {"id": "m", "dynamic_range": "hdr10", **menu, "buttons": [
                {"id": "p", "label": "Play", "x": 80, "y": 300, "action": "title:a", "transition": "white.mkv"},
                {"id": "q", "label": "More", "x": 80, "y": 380, "action": "menu:n"}]},
            {"id": "n", **menu, "buttons": [{"id": "r", "label": "Play", "x": 80, "y": 300, "action": "title:a", "transition": "hlg.mkv"}]}]))
        self.build(d)
        greys = {"smpte2084": [], "bt709": []}
        for path in self.streams(d):
            v = self.coded(path)
            self.assertEqual([v["codec_name"], v["profile"], v["width"], v["height"]], ["hevc", "Main 10", 3840, 2160])
            greys[v["color_transfer"]].append((v["r_frame_rate"], self.grey(path, crop="16:16:3700:100", at=5)))
        light = {k: [g for g in v if g[1] > 400] for k, v in greys.items()}
        self.assertEqual([len(v) for v in light.values()], [1, 1], greys)
        self.assertEqual({v[0][0] for v in light.values()}, {"60000/1001"})
        self.assertAlmostEqual(light["smpte2084"][0][1], 573, delta=3)

    def test_the_macs_encoder(self):
        """What the Mac's encoder makes is read back: a good stream goes on the disc and its speed is kept; one with key frames too far apart does not"""
        d = self.folder()
        self.video(os.path.join(d, "a.mp4"), 2, "192x108", "24000/1001")
        mac = os.path.join(d, "mac-ffmpeg")
        with open(mac, "w") as f:
            f.write(MAC.format(python=sys.executable, real=tools.find("ffmpeg")))
        os.chmod(mac, 0o755)
        self.write(d, self.project([{"id": "a", "source": "a.mp4"}], uhd={"hardware_encoder": True}))
        done = self.events("build", d, "--format", "uhd", "-o", os.path.join(d, "bad"), ONCEMORE_FFMPEG=mac, FAULT="1", ok=False)[-1]
        self.assertRegex(done["message"], r"not Blu-ray video: a group of pictures is 4[78] frames long \(a key frame at least every second\)$")
        self.assertIn("encode it with x265", done["hint"])
        done = self.events("build", d, "--format", "uhd", "-o", os.path.join(d, "out"), ONCEMORE_FFMPEG=mac)
        self.assertNotIn("error", done[-1], done[-1])
        self.assertTrue(any("in 4K" in e.get("message", "") and "hardware encoder" in e.get("message", "") for e in done))
        v = self.coded(self.streams(d)[0])
        self.assertEqual([v["profile"], v["width"], v["pix_fmt"], v["color_transfer"]], ["Main 10", 3840, "yuv420p10le", "bt709"])
        with open(os.path.join(self.home()["ONCEMORE_CONFIG"], "uhd_speed.json"), encoding="utf-8") as f:
            self.assertEqual(list(json.load(f)), ["mac"])

    def test_the_whole_disc_is_a_blu_ray_s(self):
        """A project that was a Blu-ray keeps `bluray.fit`. Its 4K disc and its AVCHD for a disc are made by one pass, told the same with the key and without it,
        where a Blu-ray with as little room is encoded twice"""
        d = self.folder()
        p = {"version": 1, "disc": {"label": "FIT", "standard": "NTSC", "aspect": "16:9", "format": "bluray", "uhd": {"end_black": 0}},
             "titles": [{"id": "a", "source": "a.mp4"}], "menus": []}
        # (its command, the encoder, the seconds of the video, the bytes of the disc, and the most this kind of disc gives a title, which does not fit)
        for command, encoder, seconds, size, most in ((("iso", "--format", "avchd"), "libx264", 3, 5_000_000, 21e6),
                                                      (("build", "--format", "uhd"), "libx265", 0.5, 2_000_000, 50e6)):
            with self.subTest(command):
                self.video(os.path.join(d, "a.mp4"), seconds, "192x108", "24000/1001")
                got = []
                for fit in ({}, {"fit": "disc"}):
                    self.write(d, {**p, "disc": {**p["disc"], "bluray": {"end_black": 0, **fit}}})
                    got.append(self.told(d, *command, ONCEMORE_TEST_BD_CAPACITY=str(size)))
                self.assertEqual(got[0], got[1])
                self.assertEqual([encoder in a for a in got[0]], [True])
                self.assertNotIn("-pass", got[0][0])
                self.assertLess(float(got[0][0][got[0][0].index("-maxrate") + 1]), most)
        self.assertIn("-pass", self.told(d, "build", "--format", "bluray", ONCEMORE_TEST_BD_CAPACITY="800000")[0])

    def test_the_case(self):
        """A 4K disc's case insert has the size of a Blu-ray's: its cases are as big, only black"""
        d = self.folder()
        self.write(d, {"version": 1, "disc": {"label": "C", "standard": "NTSC", "aspect": "16:9", "format": "uhd"}, "titles": [{"id": "a"}], "menus": []})
        self.cli("print-files", d, "--only", "jacket", "-o", os.path.join(d, "p"))
        self.assertEqual(os.listdir(os.path.join(d, "p")), ["C-jacket-bluray.pdf"])


if __name__ == "__main__":
    main()
