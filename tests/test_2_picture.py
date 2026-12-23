"""A title's own picture (DECISIONS §492): cut, mirrored, turned and coloured, read back from the discs.

Needs ffmpeg and ffprobe. The page's part is tests/test_2_picture_page.py, texts and pictures over a title
tests/test_2_picture_over.py.
"""

import glob
import json
import os
import unittest

from oncemore import schemalite
from oncemore.project import load_schema

from .engine20 import ROOT, Case

# a card: each quarter a colour of its own, so what went where is seen
CARD = {"tl": (200, 40, 40), "tr": (40, 160, 40), "bl": (40, 40, 200), "br": (200, 200, 60)}
SILENT = ["-c:v", "libx264", "-qp", "8", "-pix_fmt", "yuv420p", "-an"]


def near(a, b, off):
    return all(abs(x - y) <= off for x, y in zip(a, b))


class Picture(Case):
    """What the tests of the picture share: a card, a disc, a pixel of it."""

    def card(self, path, w=640, h=360, colors=None, rate=25, seconds=1, args=SILENT, vf=None):
        c = {k: "0x%02x%02x%02x" % v for k, v in (colors or CARD).items()}
        g = (f"color=c={c['tl']}:s={w}x{h}:r={rate}:d={seconds},drawbox=x={w // 2}:y=0:w={w // 2}:h={h // 2}:color={c['tr']}:t=fill,"
             f"drawbox=x=0:y={h // 2}:w={w // 2}:h={h // 2}:color={c['bl']}:t=fill,"
             f"drawbox=x={w // 2}:y={h // 2}:w={w // 2}:h={h // 2}:color={c['br']}:t=fill")
        # (its colours in BT.709 or BT.601 as its height says, and it says which)
        m = "bt709" if h >= 720 else "smpte170m"
        g += f",scale=out_color_matrix={m if m == 'bt709' else 'bt601'}:out_range=tv,format=yuv420p" + ("," + vf if vf else "")
        self.ffmpeg("-f", "lavfi", "-i", g, *args, "-colorspace", m, "-color_primaries", m, "-color_trc", m, path)
        return path

    @staticmethod
    def show(titles, **disc):
        return {"version": 1, "disc": dict({"label": "T", "standard": "PAL", "aspect": "16:9"}, **disc), "titles": titles}

    def disc(self, folder, project=None, **env):
        """The project built: a (stream, its first picture in it) for each title. A DVD's titles stand one after another
        in one VOB; those of a test are as long as each other."""
        if project is not None:
            self.write(folder, project)
        out = os.path.join(folder, "disc")
        self.cli("build", folder, "--fast", "-o", out, **env)
        dvd = sorted(glob.glob(os.path.join(out, "**", "VTS_*_1.VOB"), recursive=True))
        hd = sorted(glob.glob(os.path.join(out, "**", "STREAM", "*.m2ts"), recursive=True))
        self.assertTrue(dvd or hd, out)
        if hd:
            # (after the titles there may be the black that follows one)
            return [(x, 0) for x in hd[:len(self.read(folder)["titles"])]]
        self.assertEqual(len(dvd), 1)
        n = len(self.read(folder)["titles"])
        each = self.count(dvd[0]) / n
        self.assertEqual(each, int(each))
        return [(dvd[0], int(each) * k) for k in range(n)]

    def count(self, stream):
        """How many pictures it has."""
        r = self.probe(stream, "-count_packets", "-select_streams", "v:0")
        return int(r["streams"][0]["nb_read_packets"])

    def raw(self, stream, n, vf):
        """Picture `n` of a title (from 0), as `vf` makes it."""
        path, first = stream
        return self.ffmpeg("-i", path, "-map", "0:v:0", "-fps_mode", "passthrough", "-vf", f"select=eq(n\\,{first + n}),{vf}",
                           "-frames:v", "1", "-f", "rawvideo", "-")

    def rgb(self, stream, t=0.4, size=(1024, 576)):
        """(width, height, the RGB bytes) of the picture at `t` (of 25 a second), in the screen's shape."""
        v = [x for x in self.probe(stream[0])["streams"] if x["codec_type"] == "video"][0]
        (w, h), m = size, "bt709" if v["height"] >= 720 else "bt601"
        data = self.raw(stream, round(t * 25), f"scale={w}:{h}:flags=neighbor+accurate_rnd+full_chroma_int:in_color_matrix={m}:"
                                               "in_range=tv,format=rgb24")
        self.assertEqual(len(data), w * h * 3)
        return w, h, data

    @staticmethod
    def at(picture, x, y):
        """The colour at a place given as fractions, over 9x9 dots."""
        w, h, d = picture
        cx, cy = min(max(int(x * w), 4), w - 5), min(max(int(y * h), 4), h - 5)
        dots = [d[(j * w + i) * 3:(j * w + i) * 3 + 3] for j in range(cy - 4, cy + 5) for i in range(cx - 4, cx + 5)]
        return tuple(round(sum(p[k] for p in dots) / len(dots)) for k in range(3))

    def corners(self, picture, box=(0, 0, 1, 1)):
        """The colours in the middle of the four quarters of a box, by the card's names for them."""
        x, y, w, h = box
        got = []
        for fx, fy in ((.25, .25), (.75, .25), (.25, .75), (.75, .75)):
            c = self.at(picture, x + w * fx, y + h * fy)
            names = [k for k, v in CARD.items() if near(c, v, 14)]
            got.append(names[0] if names else c)
        return got


class OnTheDisc(Picture):
    def titles(self, *looks, source="card.mp4"):
        return [dict({"id": f"t{i}", "source": source, "audio": {"codec": "ac3"}}, **k) for i, k in enumerate(looks, 1)]

    LOOKS = [
        ({}, ["tl", "tr", "bl", "br"]),
        ({"flip": "horizontal"}, ["tr", "tl", "br", "bl"]),
        ({"flip": "vertical"}, ["bl", "br", "tl", "tr"]),
        ({"rotate": 180}, ["br", "bl", "tr", "tl"]),
        # (mirrored first, then turned)
        ({"flip": "horizontal", "rotate": 90, "fit": "fill"}, ["br", "tr", "bl", "tl"]),
        ({"rotate": -90, "fit": "fill"}, ["tr", "br", "tl", "bl"]),
        # (the right half alone, mirrored: its left is the card's right)
        ({"adjust": {"crop": {"x": .5, "y": 0, "w": .5, "h": 1}}, "fit": "fill"}, ["tr", "tr", "br", "br"]),
        ({"adjust": {"crop": {"x": .25, "y": .5, "w": .5, "h": .5}}, "flip": "both"}, ["br", "bl", "br", "bl"]),
    ]

    def check(self, **disc):
        d = self.folder()
        self.card(os.path.join(d, "card.mp4"))
        streams = self.disc(d, self.show(self.titles(*(k for k, _ in self.LOOKS)), **disc))
        self.assertEqual(len(streams), len(self.LOOKS))
        for (look, want), stream in zip(self.LOOKS, streams):
            with self.subTest(look):
                self.assertEqual(self.corners(self.rgb(stream)), want)

    def test_dvd(self):
        self.check()

    def test_bluray(self):
        self.check(format="bluray")

    def test_a_quarter_turn_keeps_the_shape(self):
        """An anamorphic recording lying on its side stands upright, as wide as it was high."""
        d = self.folder()
        self.card(os.path.join(d, "card.mp4"), 720, 576, vf="setsar=64/45")       # 16:9
        s = self.disc(d, self.show(self.titles({"rotate": 90, "background_color": "#404040"})))[0]
        p = self.rgb(s)
        wide = 9 / 16 * 9 / 16                                          # of a 16:9 screen
        box = ((1 - wide) / 2, 0, wide, 1)
        self.assertEqual(self.corners(p, box), ["bl", "tl", "br", "tr"])
        for x in (box[0] - .02, box[0] + wide + .02):                   # the bars begin where it ends
            self.assertTrue(near(self.at(p, x, .5), (64, 64, 64), 6), (x, self.at(p, x, .5)))

    def test_colours(self):
        """Greys and colours against the formula; black stays black; the bars keep their colour."""
        d = self.folder()
        self.card(os.path.join(d, "card.mp4"), 576, 576,                # square: bars left and right
                  {"tl": (0, 0, 0), "tr": (128, 128, 128), "bl": (200, 200, 200), "br": (150, 112, 139)})
        looks = [{"warmth": .5}, {"tint": -.5}, {"brightness": .2}, {"contrast": 1.4, "saturation": 0}, {"warmth": .5, "tint": .3}]
        streams = self.disc(d, self.show(self.titles(*({"adjust": a, "background_color": "#404040"} for a in looks))))
        got = [self.yuv(s) for s in streams]
        left = (1 - 9 / 16) / 2
        for look, pic in zip(looks, got):
            for name, (r, g, b), fx, fy in (("black", (0, 0, 0), .25, .25), ("grey", (128,) * 3, .75, .25),
                                            ("light", (200,) * 3, .25, .75), ("pink", (150, 112, 139), .75, .75)):
                y = .299 * r + .587 * g + .114 * b
                y, u, v = 16 + y * 219 / 255, 128 + (b - y) / 1.772 * 224 / 255, 128 + (r - y) / 1.402 * 224 / 255
                rh, bh = .2 * (look.get("tint", 0) + look.get("warmth", 0)), .2 * (look.get("tint", 0) - look.get("warmth", 0))
                on = max(0, y - 16) * 255 / 239                          # (nothing at black)
                u, v = u + bh * on, v + rh * on
                c, sat = look.get("contrast", 1), look.get("saturation", 1)
                y = min(255, max(0, (y - 128) * c + 128 + look.get("brightness", 0) * 255))
                u, v = (u - 128) * sat + 128, (v - 128) * sat + 128
                with self.subTest(look=look, patch=name):
                    seen = self.at(pic, left + 9 / 16 * fx, fy)
                    self.assertTrue(near(seen, (y, u, v), 5), (seen, (y, u, v)))
            self.assertTrue(near(self.at(pic, .05, .5), (16 + 64 * 219 / 255, 128, 128), 3), (look, self.at(pic, .05, .5)))

    def yuv(self, stream, t=.4):
        w, h = 720, 576
        d = self.raw(stream, round(t * 25), "format=yuv444p")
        n = w * h
        self.assertEqual(len(d), n * 3)
        return w, h, bytes(x for i in range(n) for x in (d[i], d[n + i], d[2 * n + i]))


class Clips(Picture):
    def test_a_clip_over_its_title(self):
        """What a clip leaves out is the title's, a neutral value switches it off; the joined clips each have their own."""
        d = self.folder()
        self.card(os.path.join(d, "card.mp4"))
        still = os.path.join(d, "still.png")
        self.ffmpeg("-i", os.path.join(d, "card.mp4"), "-frames:v", "1", still)
        title = {"id": "t1", "flip": "horizontal", "adjust": {"crop": {"x": 0, "y": 0, "w": 1, "h": .5}}, "fit": "fill", "clips": [
            {"source": "card.mp4"},
            {"source": "card.mp4", "flip": "none"},
            {"source": "card.mp4", "adjust": {"crop": {"x": 0, "y": 0, "w": 1, "h": 1}}},
            {"source": "still.png", "duration": 1, "rotate": 180, "flip": "none", "adjust": {"crop": {"x": 0, "y": 0, "w": .5, "h": 1}}}]}
        for form in ("dvd", "bluray"):
            s = self.disc(d, self.show([title], format=form))[0]
            for at, want in ((.5, ["tr", "tl", "tr", "tl"]), (1.5, ["tl", "tr", "tl", "tr"]), (2.5, ["tr", "tl", "br", "bl"]),
                             (3.5, ["bl", "bl", "tl", "tl"])):
                with self.subTest(form=form, at=at):
                    self.assertEqual(self.corners(self.rgb(s, at)), want)

    def test_a_trimmed_title(self):
        d = self.folder()
        self.card(os.path.join(d, "card.mp4"), seconds=3)
        s = self.disc(d, self.show([{"id": "t1", "source": "card.mp4", "in": 1, "out": 2, "rotate": 180}]))[0]
        self.assertEqual(self.corners(self.rgb(s)), ["br", "bl", "tr", "tl"])


class Fields(Picture):
    def test_a_crop_from_an_odd_line(self):
        """An interlaced recording cut from any line stays interlaced, its first field first: a bar that moves by
        the field goes only forward on the disc."""
        d = self.folder()
        src = os.path.join(d, "tape.mpg")
        self.ffmpeg("-f", "lavfi", "-i", "color=c=0x202020:s=720x576:r=50:d=1", "-f", "lavfi", "-i", "color=c=white:s=40x576:r=50:d=1",
                    "-filter_complex", "[0][1]overlay=x='40+n*12':y=0,setdar=4/3,interlace=scan=tff:lowpass=off,setfield=tff",
                    "-c:v", "mpeg2video", "-q:v", "2", "-flags", "+ilme+ildct", "-pix_fmt", "yuv420p", "-an", src)
        s = self.disc(d, self.show([{"id": "t1", "source": "tape.mpg",
                                     "adjust": {"crop": {"x": 0, "y": 101 / 576, "w": 1, "h": 374 / 576}}}], aspect="4:3"))[0]
        v = [x for x in self.probe(s[0], "-read_intervals", "%+#3", "-show_frames", "-select_streams", "v")["frames"]]
        self.assertTrue(v and all(f["interlaced_frame"] == 1 and f["top_field_first"] == 1 for f in v), v)
        w, h = 720, 288
        data = self.ffmpeg("-i", s[0], "-map", "0:v:0", "-vf", "separatefields", "-pix_fmt", "gray", "-f", "rawvideo", "-")
        places = []
        for k in range(len(data) // (w * h)):
            row = data[k * w * h + w * 144:k * w * h + w * 145]
            lit = [i for i, x in enumerate(row) if x > 128]
            places.append(sum(lit) / len(lit))
        steps = [b - a for a, b in zip(places, places[1:])]
        self.assertGreater(len(steps), 40)
        self.assertTrue(all(6 < x < 18 for x in steps), steps)           # (12 a field; swapped fields go back and forth)


class Old(Picture):
    def test_neutral_values_change_nothing(self):
        """A project whose new keys all say nothing gives the very commands of one without them."""
        d = self.folder()
        self.card(os.path.join(d, "card.mp4"))
        plain = self.show([{"id": "t1", "source": "card.mp4"}, {"id": "t2", "clips": [{"source": "card.mp4"}, {"source": "card.mp4"}]}])
        none = {"adjust": {"crop": {"x": 0, "y": 0, "w": 1, "h": 1}, "brightness": 0, "contrast": 1, "saturation": 1, "warmth": 0,
                           "tint": 0}, "rotate": 0}
        new = json.loads(json.dumps(plain))
        for t in [*new["titles"], *new["titles"][1]["clips"]]:
            t.update(json.loads(json.dumps(none)))
        # (what is in the cache for the one is used for the other: the key holds everything)
        self.write(d, plain)
        self.cli("build", d, "--fast", "-o", os.path.join(d, "disc"))
        self.write(d, new)
        said = self.events("build", d, "--fast", "-o", os.path.join(d, "disc"))
        cached = [e["message"] for e in said if "unchanged (cached)" in str(e.get("message"))]
        self.assertEqual([m for m in cached if m.startswith("Title")], ["Title 't1' unchanged (cached)", "Title 't2' unchanged (cached)"])
        new["titles"][0]["adjust"]["tint"] = .1
        self.write(d, new)
        said = self.events("build", d, "--fast", "-o", os.path.join(d, "disc"))
        self.assertEqual([e["message"] for e in said if str(e.get("message")).startswith("Title '")], ["Title 't2' unchanged (cached)"])


class Refused(Picture):
    def test_python(self):
        with open(os.path.join(ROOT, "examples", "basic", "project.oncemore.json"), encoding="utf-8") as f:
            p = json.load(f)
        t = p["titles"][0]
        t.update({"adjust": {"brightness": .1}, "rotate": 90, "flip": "both", "overlays": []})
        self.python_refuses(p, "titles[0].adjust", "titles[0].rotate", "titles[0].flip", "titles[0].overlays")

    def test_what_cannot_be(self):
        d = self.folder()
        self.card(os.path.join(d, "card.mp4"))

        def says(title, **disc):
            self.write(d, self.show([dict({"id": "t1"}, **({} if "clips" in title else {"source": "card.mp4"}), **title)], **disc))
            r = self.cli("validate", d, "--json", ok=None)
            return r.stdout
        self.assertIn("picture_turn", says({"rotate": 45}))
        self.assertIn("titles[0].adjust.crop", says({"adjust": {"crop": {"x": .5, "y": 0, "w": .6, "h": 1}}}))
        self.assertIn("titles[0].adjust.warmth", says({"adjust": {"warmth": 6}}))
        self.assertIn("titles[0].clips[0].rotate", says({"clips": [{"source": "card.mp4", "rotate": 10}]}))

    def test_a_copied_title(self):
        """A DVD says no to changing a picture that is to be copied; a Blu-ray encodes it and says why."""
        d = self.folder()
        self.ffmpeg("-f", "lavfi", "-i", "testsrc=s=720x576:r=25:d=2", "-target", "pal-dvd", "-aspect", "16:9", "-an", os.path.join(d, "a.mpg"))
        t = {"id": "t1", "source": "a.mpg", "transcode": False}
        self.write(d, self.show([t]))
        self.cli("build", d, "--fast", "-o", os.path.join(d, "disc"))
        self.write(d, self.show([dict(t, flip="vertical")]))
        r = self.cli("build", d, "--fast", "-o", os.path.join(d, "disc"), "--json", ok=False)
        self.assertIn("copy_changed", r.stdout)
        self.assertIn("it is adjusted or has text or pictures over it", r.stdout)
        self.card(os.path.join(d, "b.mp4"), 1920, 1080, rate=24)
        self.write(d, self.show([dict(t, source="b.mp4", flip="vertical")], format="bluray"))
        r = self.cli("build", d, "--fast", "-o", os.path.join(d, "disc"), "--json")
        self.assertIn("the picture is encoded for the Blu-ray anyway", r.stdout)
        self.assertIn("it is adjusted or has text or pictures over it", r.stdout)


class Menu(Picture):
    def test_a_menus_picture_is_warmer(self):
        d = self.folder()
        self.card(os.path.join(d, "a.mp4"))
        self.ffmpeg("-f", "lavfi", "-i", "color=gray:s=640x360", "-frames:v", "1", os.path.join(d, "g.png"))
        seen = {}
        for name, adjust in (("plain", {}), ("warm", {"warmth": 0.5}), ("pink", {"tint": 0.5})):
            p = self.show([{"id": "t1", "source": "a.mp4", "end_action": "menu:m"}], first_play="menu:m")
            p["menus"] = [{"id": "m", "background": "g.png", "buttons": [{"id": "b", "label": "GO", "x": 60, "y": 60, "action": "title:t1"}],
                           **({"background_adjust": adjust} if adjust else {})}]
            self.write(d, p)
            out = os.path.join(d, name)
            self.cli("build", d, "--fast", "-o", out)
            vob = max(glob.glob(os.path.join(out, "**", "V*_0.VOB"), recursive=True) + glob.glob(os.path.join(out, "**", "VIDEO_TS.VOB"), recursive=True), key=os.path.getsize)
            seen[name] = self.at(self.rgb((vob, 0), 0), .75, .75)
        r, g, b = seen["plain"]
        self.assertLess(max(r, g, b) - min(r, g, b), 6, seen)
        self.assertGreater(seen["warm"][0] - seen["warm"][2], 25, seen)
        self.assertGreater(min(seen["pink"][0], seen["pink"][2]) - seen["pink"][1], 10, seen)


class Schema(unittest.TestCase):
    def test_both_copies(self):
        with open(os.path.join(ROOT, "schema", "project.schema.json"), "rb") as a, \
                open(os.path.join(ROOT, "oncemore", "project.schema.json"), "rb") as b:
            self.assertEqual(a.read(), b.read())
        s = load_schema()
        self.assertEqual(schemalite.validate({"id": "t1", "source": "a", "chapters": [0], "rotate": 90, "overlays": [{"text": "a", "x": -5, "y": 3}]},
                                             {"$ref": "#/$defs/title"}, s), [])


if __name__ == "__main__":
    unittest.main()
