"""The 4K Blu-ray (2.0, experimental): what goes on the disc, read back from it (DECISIONS, 2.0 uhd)."""

import array
import json
import os
import subprocess

from oncemore import tools
from tests.engine20 import Case, main
from tests.test_2_avchd import video_codes as h264_codes  # noqa: F401 (the same file, another stream type)

DISPLAY = "G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(40000000,50)"
PQ = ("-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le", "-color_primaries", "bt2020", "-color_trc", "smpte2084",
      "-colorspace", "bt2020nc", "-x265-params", f"log-level=error:crf=1:hdr10=1:repeat-headers=1:keyint=24:master-display={DISPLAY}:max-cll=1200,300")
HLG = ("-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le", "-color_primaries", "bt2020", "-color_trc", "arib-std-b67",
       "-colorspace", "bt2020nc", "-x265-params", "log-level=error:crf=4")
SDR10 = ("-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le", "-color_primaries", "bt709", "-color_trc", "bt709",
         "-colorspace", "bt709", "-x265-params", "log-level=error:crf=4")


def stream_of(clpi):
    """(coding, video_format, frame_rate, dynamic range and colour space) as a clip's information file says them"""
    import struct
    with open(clpi, "rb") as f:
        data = f.read()
    at = struct.unpack(">I", data[12:16])[0] + 14
    while data[at + 3] != 0x24:
        at += 3 + data[at + 2]
    # (the shape of the picture is between them)
    return data[at + 4] >> 4, data[at + 4] & 15, data[at + 6] >> 4, data[at + 6] & 15


class Disc(Case):
    """What the tests of a 4K disc share"""

    def project(self, titles, standard="NTSC", menus=(), uhd=None, **disc):
        return {"version": 1, "disc": {"label": "FOURK", "standard": standard, "aspect": "16:9", "format": "uhd",
                                       "first_play": "menu:m" if menus else f"title:{titles[0]['id']}",
                                       "uhd": {"end_black": 0, **(uhd or {})}, **disc},
                "titles": titles, "menus": list(menus)}

    def flat(self, path, level, codec, seconds=0.5, rate="24000/1001", size="320x180", sound=True):
        """A video of one grey, `level` of 1023"""
        # (ffmpeg 9 writes the colours its pictures say, not the ones asked of the encoder)
        p, t, m = (codec[codec.index(o) + 1] for o in ("-color_primaries", "-color_trc", "-colorspace"))
        self.ffmpeg("-f", "lavfi", "-i", f"color=c=gray:s={size}:r={rate}:d={seconds},format=yuv420p10le,lutyuv=y={level}:u=512:v=512,"
                    f"setparams=color_primaries={p}:color_trc={t}:colorspace={m}",
                    *(("-f", "lavfi", "-i", f"sine=d={seconds}", "-c:a", "ac3", "-ar", "48000", "-ac", "2") if sound else ()),
                    *codec, path)
        return path

    def build(self, d, *more, command="build", out="out", fast=True):
        # (and the disc is tried: played by the app's own player, all of it read)
        done = self.events(command, d, "--format", "uhd", *(["--fast"] if fast else []), "-o", os.path.join(d, out), "--try", *more)
        self.assertNotIn("error", done[-1], done[-1])
        self.assertEqual((done[-1]["tried"].get("faults"), done[-1]["tried"].get("first")), (0, None), done[-1]["tried"])
        return done[-1], [e.get("message", "") for e in done]

    @staticmethod
    def streams(d, out="out"):
        folder = os.path.join(d, out, "BDMV", "STREAM")
        return [os.path.join(folder, n) for n in sorted(os.listdir(folder))]

    def picture(self, path, crop="16:16:1912:1072", at=0):
        """The 10-bit luma of one picture (the cut of it), as numbers"""
        raw = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-i", path, "-vf", f"select=eq(n\\,{at}),crop={crop}", "-frames:v", "1",
                              "-pix_fmt", "yuv420p10le", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        return array.array("H", raw[:len(raw) * 2 // 3])      # (the luma: a gray format would stretch it)

    def grey(self, path, **kw):
        return sum(self.picture(path, **kw)) / 256

    def coded(self, path):
        return self.probe(path)["streams"][0]


class Uhd(Disc):
    def test_python_refuses(self):
        t = {"id": "a", "source": "a.mp4"}
        base = self.project([t])
        self.python_refuses(base, "disc.format", "disc.uhd")
        base["disc"].update(format="dvd")
        del base["disc"]["uhd"]
        t["dynamic_range"] = "sdr"
        self.python_refuses(base, "titles[0].dynamic_range")

    def test_a_disc(self):
        """A film with a menu, subtitles and the black after it: every stream of it HEVC at 3840x2160, in 0300 files"""
        d = self.folder()
        self.video(os.path.join(d, "film.mp4"), 1, rate="24000/1001")
        with open(os.path.join(d, "s.srt"), "w") as f:
            f.write("1\n00:00:00,100 --> 00:00:00,900\nHello\n")
        self.write(d, self.project(
            [{"id": "a", "source": "film.mp4", "subtitles": [{"file": "s.srt", "lang": "en"}], "end_action": "menu:m", "remote_menu": "pop"}],
            uhd={"end_black": 1, "target": "BD50"},
            menus=[{"id": "m", "background_color": "#ffffff", "buttons": [{"id": "p", "label": "Play", "x": 80, "y": 300, "action": "title:a"}]},
                   {"id": "pop", "popup_shows": "buttons", "buttons": [{"id": "r", "label": "Again", "x": 80, "y": 380, "action": "title:a"}]}]))
        done, said = self.build(d)
        self.assertEqual((done["disc"]["format"], done["disc"]["target"]), ("uhd", "BD50"))
        self.assertTrue(any("A 4K disc is an experiment" in m for m in said), said)
        with open(os.path.join(d, "out", "BDMV", "index.bdmv"), "rb") as f:
            self.assertEqual(f.read(8), b"INDX0300")
        self.assertFalse(os.path.exists(os.path.join(d, "out", "AACS")))
        kinds = set()
        for path in self.streams(d):
            v = self.coded(path)
            self.assertEqual([v[k] for k in ("codec_name", "profile", "level", "width", "height", "pix_fmt", "color_transfer")],
                             ["hevc", "Main 10", 153, 3840, 2160, "yuv420p10le", "bt709"], path)
            name = os.path.splitext(os.path.basename(path))[0]
            codes = stream_of(os.path.join(d, "out", "BDMV", "CLIPINF", name + ".clpi"))
            self.assertEqual((codes[0], codes[2:]), (8, (0, 1)))
            kinds.add((codes[1], v["r_frame_rate"]))
        self.assertEqual(kinds, {(1, "24000/1001"), (7, "60000/1001")})
        # the menu's white is the disc's white, and its buttons are drawn at 1920x1080
        menu = next(p for p in self.streams(d) if self.coded(p)["r_frame_rate"] == "60000/1001")
        self.assertAlmostEqual(self.grey(menu, crop="16:16:3700:100"), 940, delta=3)
        # again: nothing is encoded, on a disc of another size too
        p = self.read(d)
        p["disc"]["uhd"]["target"] = "BD25"
        p["disc"]["uhd"]["aacs_folder"] = True
        self.write(d, p)
        said = self.build(d)[1]
        self.assertTrue(any("'a' unchanged (cached)" in m for m in said), said)
        self.assertEqual(os.listdir(os.path.join(d, "out", "AACS")), [])
        # one menu in HDR10: its white is ordinary white (203 nits)
        p["menus"][0]["dynamic_range"] = "hdr10"
        self.write(d, p)
        self.build(d)
        menu = next(x for x in self.streams(d) if self.coded(x)["color_transfer"] == "smpte2084")
        self.assertAlmostEqual(self.grey(menu, crop="16:16:3700:100"), 573, delta=3)

    def test_ranges(self):
        """HDR10 as it is, HLG, ordinary video made HDR10, HDR made ordinary: each grey where BT.2100 and BT.2408 put it"""
        d = self.folder()
        self.flat(os.path.join(d, "pq.mkv"), 573, PQ)
        self.flat(os.path.join(d, "hlg.mkv"), 721, HLG)       # 75 %: 203 nits
        self.flat(os.path.join(d, "white.mkv"), 940, SDR10)
        self.write(d, self.project(
            [{"id": "pq", "source": "pq.mkv"}, {"id": "hlg", "source": "hlg.mkv"}, {"id": "up", "source": "white.mkv", "dynamic_range": "hdr10"},
             {"id": "white", "source": "white.mkv", "overlays": [{"text": "x", "x": 5, "y": 5, "start": 0, "end": 0.4}]},
             {"id": "down", "source": "pq.mkv", "dynamic_range": "sdr"},
             {"id": "both", "clips": [{"source": "pq.mkv"}, {"source": "white.mkv"}]}]))
        done, said = self.build(d)
        out = dict(zip(["pq", "hlg", "up", "white", "down", "both"], self.streams(d)))
        got = {k: self.coded(p)["color_transfer"] for k, p in out.items()}
        self.assertEqual(got, {"pq": "smpte2084", "hlg": "smpte2084", "up": "smpte2084", "white": "bt709", "down": "bt709", "both": "smpte2084"})
        for k in ("pq", "hlg", "up", "both"):
            self.assertAlmostEqual(self.grey(out[k]), 573, delta=3, msg=k)
        self.assertAlmostEqual(self.grey(out["both"], at=18), 573, delta=3)
        self.assertAlmostEqual(self.grey(out["white"]), 940, delta=2)
        self.assertGreater(self.grey(out["down"]), 500)
        for name, codes in (("00001", (1, 2)), ("00002", (1, 2)), ("00004", (0, 1))):
            path = os.path.join(d, "out", "BDMV", "CLIPINF", name + ".clpi")
            if os.path.exists(path):
                self.assertEqual(stream_of(path)[2:], codes, name)
        # what the recording says of its display, once; none is made up
        log = subprocess.run([tools.find("ffprobe"), "-v", "error", "-show_frames", "-read_intervals", "%+#1", "-select_streams", "v", out["pq"]],
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(log.count("side_data_type=Mastering display metadata"), 1)
        self.assertIn("max_luminance=40000000/10000", log)
        self.assertIn("max_content=1200", log)
        text = " ".join(said)
        self.assertIn('"hlg" is HLG; it is changed to HDR10', text)
        self.assertIn("mixes HDR and ordinary titles", text)
        self.assertIn('"pq" is 320×180', text)

    def test_ten_bits_all_the_way(self):
        """Sixteen greys one step of ten bits apart, with a look and a text over them, joined and trimmed, stay sixteen (eight bits have four); white letters over
        HDR are ordinary white (203 nits)"""
        d = self.folder()
        self.ffmpeg("-f", "lavfi", "-i", "color=c=gray:s=960x540:d=0.6:r=24000/1001,format=yuv420p10le,geq=lum='500+floor(16*X/W)':cb=512:cr=512",
                    "-c:v", "ffv1", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", os.path.join(d, "ramp.mkv"))
        self.flat(os.path.join(d, "pq.mkv"), 200, PQ, 0.3)
        box = {"file": "w.png", "x": 0, "y": 0, "w": 300, "start": 0, "end": 2}
        self.ffmpeg("-f", "lavfi", "-i", "color=c=white:s=64x64", "-frames:v", "1", os.path.join(d, "w.png"))
        self.write(d, self.project(
            [{"id": "r", "clips": [{"source": "ramp.mkv", "in": 0.2, "out": 0.4}, {"source": "ramp.mkv", "in": 0.1, "out": 0.3}],
              "adjust": {"contrast": 1.1}, "overlays": [{"text": "x", "x": 5, "y": 5, "start": 0, "end": 0.4}]},
             {"id": "h", "source": "pq.mkv", "overlays": [box]}], uhd={"quality": 1}))
        self.build(d, fast=False)
        ramp, hdr = self.streams(d)
        greys = [self.grey(ramp, crop=f"16:16:{240 * n + 112}:1500") for n in range(16)]
        self.assertTrue(all(b - a > 0.5 for a, b in zip(greys, greys[1:])), greys)
        self.assertAlmostEqual(self.grey(hdr, crop="16:16:100:100"), 573, delta=2)
        self.assertAlmostEqual(self.grey(hdr, crop="16:16:3700:2000"), 200, delta=2)

    def test_rates(self):
        """30p twice, each field a picture, a film as it is, and joined ones"""
        d = self.folder()
        self.video(os.path.join(d, "p30.mp4"), 1, rate="30000/1001")
        self.video(os.path.join(d, "p24.mp4"), 2, rate="24000/1001")
        self.ffmpeg("-f", "lavfi", "-i", "testsrc=s=320x180:r=60000/1001:d=1", "-vf", "interlace,setfield=tff", "-c:v", "libx264", "-flags",
                    "+ildct+ilme", "-pix_fmt", "yuv420p", os.path.join(d, "i.mp4"))
        self.write(d, self.project([{"id": "p30", "source": "p30.mp4"}, {"id": "i", "source": "i.mp4"}, {"id": "p24", "source": "p24.mp4"},
                                    {"id": "mix", "clips": [{"source": "p30.mp4"}, {"source": "p24.mp4"}]}]))
        self.build(d)
        rates = [self.coded(p)["r_frame_rate"] for p in self.streams(d)]
        self.assertEqual(rates, ["60000/1001", "60000/1001", "24000/1001", "24000/1001"])
        # (a field each: the pictures of the interlaced one are not two and two alike)
        md5 = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-i", self.streams(d)[1], "-map", "v", "-vf", "scale=320:180", "-f",
                              "framemd5", "-"], capture_output=True, text=True, check=True).stdout
        sums = [ln.split(",")[-1] for ln in md5.splitlines() if not ln.startswith("#")][:40]
        self.assertGreater(len(set(sums)), 30)

    def test_the_plan(self):
        """What fits: 50 Mbit/s at most, a hint when it is little, the next size named"""
        d = self.folder()
        self.ffmpeg("-f", "lavfi", "-i", "color=c=gray:s=64x36:r=1:d=14400", "-c:v", "libx264", "-preset", "ultrafast", os.path.join(d, "l.mp4"))
        self.write(d, self.project([{"id": "l", "source": "l.mp4"}]))
        done = self.events("validate", d)[-1]
        self.assertEqual(done["capacity_bytes"], 25025314816)
        rate = done["budget"]["titles"][0]["video_bps"]
        self.assertTrue(12.5e6 < rate < 14e6, rate)
        text = " ".join(done["warnings"])
        self.assertIn("which is little for 4K. A 50 GB disc or a shorter show looks better", text)
        p = self.read(d)
        p["disc"]["uhd"]["target"] = "BD100"
        self.write(d, p)
        done = self.events("validate", d)[-1]
        self.assertGreater(done["capacity_bytes"], 100_000_000_000)
        self.assertTrue(48e6 < done["budget"]["titles"][0]["video_bps"] <= 50e6)
        self.assertIn("100 GB discs are refused or stutter", " ".join(done["warnings"]))

    def test_as_it_is(self):
        """HEVC with "do not encode": the same pictures, and why another cannot"""
        d = self.folder()
        self.ffmpeg("-f", "lavfi", "-i", "testsrc=s=3840x2160:r=24000/1001:d=1.3", "-f", "lavfi", "-i", "sine=d=1.3", "-c:a", "ac3",
                    *PQ, os.path.join(d, "big.mkv"))
        self.flat(os.path.join(d, "small.mkv"), 500, PQ)
        self.write(d, self.project([{"id": "big", "source": "big.mkv", "transcode": False}]))
        done, said = self.build(d)
        self.assertIn('"big" is used as it is', " ".join(said))

        def pictures(path):
            return subprocess.run([tools.find("ffmpeg"), "-v", "error", "-i", path, "-map", "v", "-f", "md5", "-"], capture_output=True,
                                  check=True).stdout
        self.assertEqual(pictures(self.streams(d)[0]), pictures(os.path.join(d, "big.mkv")))
        self.write(d, self.project([{"id": "small", "source": "small.mkv", "transcode": False}]))
        got = self.events("validate", d)[-1]
        self.assertIn("the frame is 320x180, not 3840x2160", str(got))

    def test_only_the_sound_changed(self):
        """The picture of a 4K title, hours of work on a long one, is not made again for its sound (§493); and the moment that takes is not kept as the speed of an encode"""
        d = self.folder()
        self.flat(os.path.join(d, "a.mkv"), 500, PQ, seconds=1.2)
        p = self.project([{"id": "a", "source": "a.mkv"}])
        self.write(d, p)

        def pictures(out):
            return subprocess.run([tools.find("ffmpeg"), "-v", "error", "-i", self.streams(d, out)[0], "-map", "v", "-f", "framemd5", "-"],
                                  capture_output=True, check=True, text=True).stdout.splitlines()[-20:]

        def speed():
            with open(os.path.join(self.home()["ONCEMORE_CONFIG"], "uhd_speed.json"), encoding="utf-8") as f:
                return f.read()
        self.assertNotIn("only the sound changed", " ".join(self.build(d, "--verbose")[1]))
        before = speed()
        p["titles"][0]["audio"] = {"own_db": -6}
        self.write(d, p)
        self.assertIn("only the sound changed", " ".join(self.build(d, "--verbose", out="second")[1]))
        self.assertEqual([x.split(",")[-1] for x in pictures("second")], [x.split(",")[-1] for x in pictures("out")])
        self.assertEqual(speed(), before)

    def test_left_to_itself(self):
        """transcode "auto" never puts a file on a 4K disc as it is; it says whether the person could, and of a file that cannot why"""
        d = self.folder()
        self.ffmpeg("-f", "lavfi", "-i", "testsrc=s=3840x2160:r=24000/1001:d=1.3", "-f", "lavfi", "-i", "sine=d=1.3", "-c:a", "ac3",
                    *PQ, os.path.join(d, "big.mkv"))
        self.flat(os.path.join(d, "small.mkv"), 500, PQ)
        both = [{"id": "big", "source": "big.mkv", "transcode": "auto"}, {"id": "small", "source": "small.mkv", "transcode": "auto"}]
        self.write(d, self.project(both))
        auto = self.events("validate", d)[-1]["auto"]
        self.assertEqual((auto["big"]["copy"], auto["big"]["why"], auto["big"]["said"]), (False, "uhd", []))
        self.assertEqual((auto["small"]["copy"], auto["small"]["why"]), (False, "video"))
        self.assertIn("the frame is 320x180, not 3840x2160 with square pixels", auto["small"]["said"])
        both[0]["dynamic_range"] = "sdr"
        self.write(d, self.project(both))
        auto = self.events("validate", d)[-1]["auto"]
        self.assertEqual((auto["big"]["copy"], auto["big"]["said"]), (False, ["its colours are changed for the disc"]))
        # (what the app asks of one title, whatever is chosen: the file is read for it)
        del both[0]["dynamic_range"]
        both.append({"id": "rare", "source": "rare.mkv", "transcode": False})
        self.ffmpeg("-f", "lavfi", "-i", "testsrc=s=3840x2160:r=24000/1001:d=2.5", *(x.replace("keyint=24", "keyint=240") for x in PQ),
                    os.path.join(d, "rare.mkv"))
        for way in ("auto", True, False):
            both[0]["transcode"] = way
            self.write(d, self.project(both))
            server = self.serve(d)
            ask = lambda t: server.call("/api/copy_check", "POST", {"project": self.read(d), "title": t, "auto": True})[1]["check"]  # noqa: B023, E731
            self.assertEqual({k: ask("big")[k] for k in ("copy", "why", "said")}, {"copy": False, "why": "uhd", "said": []}, way)
            self.assertGreater(ask("big")["bps"], 0)
        self.assertEqual((ask("rare")["why"], ask("rare")["said"]), ("video", ["a group of pictures is 60 frames long (a key frame at least every second)"]))

    def test_an_image_and_the_test_disc(self):
        """The image says early or late that it is a 4K disc's (what the burning asks), and the player's test disc has both colours"""
        d = self.folder()
        self.flat(os.path.join(d, "a.mkv"), 500, SDR10)
        self.write(d, self.project([{"id": "a", "source": "a.mkv"}]))
        done = self.build(d, command="iso", out="a.iso")[0]
        self.assertEqual(os.path.basename(done["iso"]), "a.iso")
        with open(done["iso"], "rb") as f:
            head = f.read(32 << 20)
        self.assertEqual(head.find(b"INDX0300") % 2048, 0)
        t = os.path.join(d, "test")
        self.cli("testdisc", t, "--format", "uhd")
        p = self.read(t)
        self.assertEqual((p["disc"]["format"], p["titles"][1]["dynamic_range"]), ("uhd", "hdr10"))
        self.assertTrue(self.events("validate", t)[-1]["valid"])
        with open(os.path.join(t, "TEST-CHECKLIST.md"), encoding="utf-8") as f:
            words = f.read()
        self.assertIn("4K Blu-ray", words)
        self.assertIn("| 13 | 4K | 本編の再生中に", words)

    def test_the_assistant_builds_one(self):
        """The MCP tool `build` takes 4K and AVCHD, and says so; asked as 1.6 it does not"""
        d = self.folder()
        self.flat(os.path.join(d, "a.mkv"), 500, SDR10)
        self.write(d, self.project([{"id": "a", "source": "a.mkv"}]))

        def ask(*calls, **env):
            lines = [{"method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
                     *calls]
            p = subprocess.Popen([self.engine, "cli", "mcp", "--root", d], env=dict(os.environ, **self.home(), **env), text=True,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.addCleanup(p.stdout.close)
            self.addCleanup(p.wait)
            self.addCleanup(p.kill)
            got = []
            for n, line in enumerate(lines):
                p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": n, **line}) + "\n")
                p.stdin.flush()
                got.append(json.loads(p.stdout.readline())["result"])
            return p, got[1:]
        tool = {"method": "tools/list", "params": {}}

        def call(name, **arguments):
            return {"method": "tools/call", "params": {"name": name, "arguments": {"folder": d, **arguments}}}

        def formats(r):
            return next(t for t in r["tools"] if t["name"] == "build")["inputSchema"]["properties"]["format"]["enum"]
        p, (old, no) = ask(tool, call("build", format="uhd"), ONCEMORE_AS_1_6="1")
        self.assertEqual(formats(old), ["dvd", "bluray", "web"])
        self.assertTrue(no["isError"])
        for fmt in ("avchd", "uhd"):
            with self.subTest(fmt):
                p, (new, begun) = ask(tool, call("build", format=fmt, fast=True))
                self.assertIn(fmt, formats(new))
                self.assertFalse(begun.get("isError"), begun)
                n, done = 10, {}
                while not done.get("done"):
                    n += 1
                    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": n, **call("build_status", job=begun["structuredContent"]["job"])}) + "\n")
                    p.stdin.flush()
                    answer = json.loads(p.stdout.readline())
                    self.assertIn("result", answer, answer)
                    done = answer["result"]["structuredContent"]
                self.assertTrue(done["ok"], done)
                self.assertEqual(done["result"]["disc"]["format"], fmt)
                self.assertTrue(os.path.isfile(done["result"]["iso"]))
                p.stdin.close()

    def test_the_others_are_as_before(self):
        """disc.uhd in a project changes no command of its DVD and its Blu-ray"""
        d = self.folder()
        self.video(os.path.join(d, "a.mp4"), 1)
        p = self.project([{"id": "a", "source": "a.mp4", "dynamic_range": "hdr10"}], bluray={"end_black": 0})
        self.write(d, p)
        for fmt, name in (("dvd", "D"), ("bluray", "B")):
            self.events("build", d, "--format", fmt, "--fast", "-o", os.path.join(d, name))
        del p["disc"]["uhd"], p["titles"][0]["dynamic_range"]
        p["disc"]["format"] = "dvd"
        self.write(d, p)
        for fmt, name in (("dvd", "D"), ("bluray", "B")):
            said = [e.get("message", "") for e in self.events("build", d, "--format", fmt, "--fast", "-o", os.path.join(d, name))]
            self.assertTrue(any("unchanged (cached)" in m for m in said), (fmt, said))


if __name__ == "__main__":
    main()
