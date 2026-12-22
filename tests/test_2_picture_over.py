"""Texts and pictures over a title (DECISIONS §492), read back from the discs: when they are there, where, and how they fade.

Needs ffmpeg and ffprobe, and a font (FreeSans or any the engine finds). The page's part is tests/test_2_picture_over_page.py.
"""

import glob
import json
import os
import unittest

from .test_2_picture import Picture, near

GREY = "0x606060"


class Over(Picture):
    """A grey film with things over it."""

    def film(self, d, name="film.mp4", w=320, h=180, rate=25, seconds=2, color=GREY):
        path = os.path.join(d, name)
        self.ffmpeg("-f", "lavfi", "-i", f"color=c={color}:s={w}x{h}:r={rate}:d={seconds}", "-c:v", "libx264", "-qp", "8", "-pix_fmt", "yuv420p", "-an", path)
        return path

    def logo(self, d, name="logo.png", w=80, h=80, color="0xFFFFFF@1.0"):
        path = os.path.join(d, name)
        self.ffmpeg("-f", "lavfi", "-i", f"color=c={color}:s={w}x{h}:d=1,format=rgba", "-frames:v", "1", path)
        return path

    def lums(self, stream, box, count=None):
        """The mean luma of each picture inside a box of the frame (x, y, w, h in dots of the stream)."""
        path, first = stream
        x, y, w, h = box
        data = self.ffmpeg("-i", path, "-map", "0:v:0", "-fps_mode", "passthrough", "-vf", f"crop={w}:{h}:{x}:{y},scale=1:1:flags=area,format=gray", "-f", "rawvideo", "-")
        return list(data[first:first + count if count else None])

    @staticmethod
    def runs(lums, at):
        """The first and the last picture brighter than `at`."""
        lit = [i for i, v in enumerate(lums) if v > at]
        return (lit[0], lit[-1], len(lit)) if lit else None


class When(Over):
    def check(self, standard="PAL", rate=25, seconds=2, **disc):
        d = self.folder()
        self.film(d, rate=rate, seconds=seconds)
        self.logo(d)
        over = [{"file": "logo.png", "x": 100, "y": 100, "w": 100, "start": .4, "end": 1.2},
                {"file": "logo.png", "x": 400, "y": 100, "w": 100, "h": 50},
                {"file": "logo.png", "x": 100, "y": 300, "w": 100, "start": 1.6},
                {"file": "logo.png", "x": 400, "y": 300, "w": 100, "hidden": True}]
        titles = [{"id": "t1", "source": "film.mp4", "overlays": over}, {"id": "t2", "source": "film.mp4"}]
        s = self.disc(d, self.show(titles, standard=standard, **disc))
        n = round(rate * seconds)
        self.assertEqual([self.count(x[0]) for x in s] if s[0][0] != s[1][0] else [self.count(s[0][0]) // 2] * 2, [n, n])
        hd = disc.get("format") == "bluray"
        kx, ky = (1920 / 720, 1080 / (576 if standard == "PAL" else 480)) if hd else (1, 1)
        box = lambda x, y, w, h: (int(x * kx) // 2 * 2, int(y * ky) // 2 * 2, int(w * kx) // 2 * 2, int(h * ky) // 2 * 2)
        a, b = round(.4 * rate), round(1.2 * rate)
        self.assertEqual(self.runs(self.lums(s[0], box(120, 110, 50, 30), n), 180), (a, b - 1, b - a))
        self.assertEqual(self.runs(self.lums(s[0], box(420, 110, 50, 30), n), 180), (0, n - 1, n))
        self.assertEqual(self.runs(self.lums(s[0], box(120, 310, 50, 30), n), 180), (round(1.6 * rate), n - 1, n - round(1.6 * rate)))
        self.assertIsNone(self.runs(self.lums(s[0], box(420, 310, 50, 30), n), 180))       # hidden
        self.assertIsNone(self.runs(self.lums(s[1], box(120, 110, 50, 30), n), 180))       # the other title
        # (100 wide and 50 high; the one without a height is square on the screen)
        self.assertIsNone(self.runs(self.lums(s[0], box(420, 154, 50, 20), n), 180))

    def test_pal(self):
        self.check()

    def test_ntsc(self):
        self.check("NTSC", 30000 / 1001)

    def test_bluray(self):
        self.check(format="bluray")

    def test_bluray_film(self):
        self.check("NTSC", 24000 / 1001, seconds=1001 * 48 / 24000, format="bluray")

    def test_fade(self):
        """Half-way through a fade it is half there; two fades longer than it is shown meet in its middle."""
        d = self.folder()
        self.film(d, seconds=3)
        self.logo(d)
        over = [{"file": "logo.png", "x": 100, "y": 100, "w": 100, "start": .4, "end": 2.4, "fade_in": .8, "fade_out": .4},
                {"file": "logo.png", "x": 400, "y": 100, "w": 100, "start": 1, "end": 1.8, "fade_in": 3, "fade_out": 3},
                {"file": "logo.png", "x": 100, "y": 300, "w": 100, "opacity": .5}]
        s = self.disc(d, self.show([{"id": "t1", "source": "film.mp4", "overlays": over}]))[0]
        v = self.lums(s, (120, 110, 50, 30))
        low, high = v[0], v[45]
        self.assertGreater(high - low, 110)
        self.assertAlmostEqual(v[20], (low + high) / 2, delta=8)
        self.assertAlmostEqual(v[55], (low + high) / 2, delta=10)
        self.assertEqual((v[9], v[60]), (low, low))
        self.assertTrue(all(b >= a - 1 for a, b in zip(v[10:30], v[11:31])), v)
        w = self.lums(s, (420, 110, 50, 30))
        self.assertGreater(max(w), low + 90)
        self.assertIn(w.index(max(w)), (34, 35, 36))
        half = self.lums(s, (120, 310, 50, 30))[30]
        self.assertAlmostEqual(half, (low + high) / 2, delta=3)

    def test_trimmed(self):
        """Times are the recording's: a title that begins later finds an overlay already there, part-way through its fade."""
        d = self.folder()
        self.film(d, seconds=4)
        self.logo(d)
        over = [{"file": "logo.png", "x": 100, "y": 100, "w": 100, "start": .5, "end": 2, "fade_in": 1},
                {"file": "logo.png", "x": 400, "y": 100, "w": 100, "start": 1.4, "end": 5},
                {"file": "logo.png", "x": 100, "y": 300, "w": 100, "start": 0, "end": .8},
                {"file": "logo.png", "x": 400, "y": 300, "w": 100}]
        p = self.show([{"id": "t1", "source": "film.mp4", "in": 1, "out": 3, "overlays": over}])
        self.write(d, p)
        r = self.cli("check", d, "--json", ok=None)
        self.assertIn("titles[0].overlays[2]: it is outside the part of the title that plays", r.stdout + r.stderr)
        s = self.disc(d)[0]
        v = self.lums(s, (120, 110, 50, 30))
        self.assertEqual(len(v), 50)
        self.assertGreater(v[0], v[-1] + 40)                          # (half there at once)
        self.assertGreater(v[14], v[0] + 40)
        self.assertEqual(self.runs(v, v[-1] + 20)[1], 24)
        self.assertEqual(self.runs(self.lums(s, (420, 110, 50, 30)), 180), (10, 49, 40))
        self.assertIsNone(self.runs(self.lums(s, (120, 310, 50, 30)), 180))
        self.assertEqual(self.runs(self.lums(s, (420, 310, 50, 30)), 180), (0, 49, 50))


class Joined(Over):
    def test_over_clips_with_fields(self):
        """Over a join: there in every picture, woven once with the clips, the disc still interlaced."""
        d = self.folder()
        for name, colour in (("a.mpg", "0x404040"), ("b.mpg", "0x707070")):
            self.ffmpeg("-f", "lavfi", "-i", f"color=c={colour}:s=720x576:r=50:d=1,setdar=4/3,interlace=scan=tff:lowpass=off,setfield=tff",
                        "-c:v", "mpeg2video", "-q:v", "2", "-flags", "+ilme+ildct", "-pix_fmt", "yuv420p", "-an", os.path.join(d, name))
        self.logo(d)
        s = self.disc(d, self.show([{"id": "t1", "clips": [{"source": "a.mpg"}, {"source": "b.mpg"}], "overlays": [
            {"file": "logo.png", "x": 100, "y": 100, "w": 100, "start": .6, "end": 1.4}]}], aspect="4:3"))[0]
        f = self.probe(s[0], "-read_intervals", "%+#3", "-show_frames", "-select_streams", "v")["frames"]
        self.assertTrue(f and all(x["interlaced_frame"] == 1 and x["top_field_first"] == 1 for x in f), f)
        self.assertEqual(self.count(s[0]), 50)
        self.assertEqual(self.runs(self.lums(s, (120, 110, 50, 30)), 180), (15, 34, 20))
        under = self.lums(s, (300, 300, 50, 30))
        self.assertLess(under[24], under[25] - 25)
        # its lower edge is drawn softly over two lines, not on one field alone
        col = self.raw(s, 20, "crop=2:40:140:180,scale=1:40:flags=area,format=gray")
        edge = [x for x in col if min(col) + 12 < x < max(col) - 12]
        self.assertTrue(edge, list(col))


class Place(Over):
    @staticmethod
    def put(p, x):
        open(p, 'wb').write(x)
        return p

    def boxes(self, stream, w, h, at=150):
        """The box of what is bright in picture 5, as fractions of the frame."""
        d = self.raw(stream, 5, "format=gray")
        self.assertEqual(len(d), w * h)
        rows = [y for y in range(h) if max(d[y * w:(y + 1) * w]) > at]
        cols = [x for x in range(w) if max(d[x::w]) > at]
        return cols[0] / w, rows[0] / h, (cols[-1] + 1) / w, (rows[-1] + 1) / h

    def test_dvd_equals_bluray(self):
        for aspect in ("16:9", "4:3"):
            with self.subTest(aspect):
                got = []
                for fmt in ("dvd", "bluray"):
                    d = self.folder()
                    self.film(d, w=720 if aspect == "16:9" else 480, h=404 if aspect == "16:9" else 360, seconds=1, color="black")
                    self.logo(d)
                    s = self.disc(d, self.show([{"id": "t1", "source": "film.mp4", "aspect": aspect, "overlays": [
                        {"file": "logo.png", "x": 72, "y": 96, "w": 144, "h": 96, "rotate": 0},
                        {"text": "Hi", "x": 400, "y": 400, "size": 60}]}], format=fmt, aspect=aspect))[0]
                    w, h = (720, 576) if fmt == "dvd" else (1920, 1080)
                    b = self.boxes(s, w, h)
                    if fmt == "bluray" and aspect == "4:3":            # (its own picture between the bars)
                        b = ((b[0] * 1920 - 240) / 1440, b[1], (b[2] * 1920 - 240) / 1440, b[3])
                    got.append(b)
                for a, b in zip(*got):
                    self.assertAlmostEqual(a, b, delta=.004)
                self.assertAlmostEqual(got[0][0], .1, delta=.003)
                self.assertAlmostEqual(got[0][1], 96 / 576, delta=.004)

    def test_partly_and_wholly_outside(self):
        d = self.folder()
        self.film(d, seconds=1, color="black")
        self.logo(d)
        over = [{"file": "logo.png", "x": -50, "y": -40, "w": 100, "h": 100}, {"file": "logo.png", "x": 800, "y": 100, "w": 100, "h": 50}]
        self.write(d, self.show([{"id": "t1", "source": "film.mp4", "overlays": over}]))
        r = self.cli("build", d, "--fast", "-o", os.path.join(d, "out"))
        self.assertIn("titles[0].overlays[1]: it is outside the picture, so it is not seen", r.stdout + r.stderr)
        s = self.disc(d)[0]
        self.assertEqual(self.boxes(s, 720, 576)[:2], (0, 0))
        self.assertAlmostEqual(self.boxes(s, 720, 576)[2], 50 / 720, delta=.004)

    def test_letters_as_drawn_on_the_film(self):
        """A text with an outline, a shadow and a half-clear colour is what drawtext makes on the film itself."""
        from oncemore import tools
        d = self.folder()
        self.film(d, w=768, h=576, seconds=1, color="0x305090")
        font = sorted(glob.glob("/usr/share/fonts/**/FreeSans.ttf", recursive=True) + glob.glob("/usr/share/fonts/**/DejaVuSans.ttf", recursive=True)
                      + glob.glob("/System/Library/Fonts/Supplemental/Arial.ttf"))[0]
        import shutil
        shutil.copy(font, os.path.join(d, "f.ttf"))
        s = self.disc(d, self.show([{"id": "t1", "source": "film.mp4", "overlays": [
            {"text": "Recital", "x": 90, "y": 200, "size": 80, "color": "#FFE00080", "outline": "#200040", "outline_width": 3, "shadow": "#000000A0",
             "shadow_offset": 6, "font": "f.ttf"}]}], format="bluray", aspect="4:3"))[0]
        got = self.ffmpeg("-i", s[0], "-map", "0:v:0", "-frames:v", "1", "-vf", "scale=480:270:flags=area:in_color_matrix=bt709:in_range=tv,format=rgb24", "-f", "rawvideo", "-")
        want = self.ffmpeg("-i", os.path.join(d, "film.mp4"), "-frames:v", "1", "-filter_complex",
                           "scale=1440:1080,pad=1920:1080:240:0,format=rgb24,"
                           f"drawtext=fontfile={os.path.join(d, 'f.ttf')}:text=Recital:x=420:y=375:fontsize=150:fontcolor=0xFFE000@0.502:"
                           "borderw=6:bordercolor=0x200040:shadowcolor=0x000000@0.627:shadowx=11:shadowy=11,scale=480:270:flags=area,format=rgb24", "-f", "rawvideo", "-")
        self.assertTrue(tools.find("ffmpeg"))
        if os.environ.get("KEEP"): [self.ffmpeg("-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "480x270", "-i", self.put(os.environ["KEEP"] + n, x), os.environ["KEEP"] + n + ".png") for n, x in (("got", got), ("want", want))]
        far = [abs(a - b) for a, b in zip(got, want)]
        self.assertLess(sum(far) / len(far), 3)
        # where the letters are, and not only the film round them
        ink = [i for i in range(0, len(want), 3) if abs(want[i] - want[0]) > 60 and i % 1440 > 300]
        self.assertGreater(len(ink), 400)
        inside = [max(abs(got[i + k] - want[i + k]) for k in range(3)) for i in ink]
        self.assertLess(sum(inside) / len(inside), 14, "letters unlike those drawn on the film")


class Kept(Over):
    def test_drawn_once(self):
        """The cache holds the picture of a text by what is drawn: another time draws nothing, another word does; the
        encoded title is found again when an overlay is hidden and shown."""
        d = self.folder()
        self.film(d, seconds=1)
        one = {"text": "One", "x": 100, "y": 100, "start": 0, "end": .4}
        p = self.show([{"id": "t1", "source": "film.mp4", "overlays": [one]}])
        kept = lambda: sorted(x for x in glob.glob(os.path.join(self.home()["ONCEMORE_CACHE"], "**", "overlays", "ov-*"), recursive=True))
        encoded = lambda said: "cached" in json.dumps(said).lower()

        def build():
            self.write(d, p)
            return self.events("build", d, "--fast", "-o", os.path.join(d, "disc"))
        self.assertFalse(encoded(build()))
        first = kept()
        self.assertEqual(len(first), 1, first)
        when = os.stat(first[0]).st_mtime_ns
        one["start"] = .2
        self.assertFalse(encoded(build()))
        self.assertEqual((kept(), os.stat(first[0]).st_mtime_ns), (first, when))
        one["hidden"] = True
        self.assertFalse(encoded(build()))
        del one["hidden"]
        self.assertTrue(encoded(build()))
        self.assertEqual(kept(), first)
        one["text"] = "Two"
        self.assertFalse(encoded(build()))
        self.assertEqual(len(kept()), 2)


class Refused(Over):
    def test_sentences(self):
        d = self.folder()
        self.film(d, seconds=1)
        self.logo(d)
        self.write(d, self.show([{"id": "t1", "source": "film.mp4", "overlays": [
            {"x": 1, "y": 1}, {"x": 1, "y": 1, "text": "a", "file": "logo.png", "w": 4}, {"x": 1, "y": 1, "text": "a", "start": 2, "end": 1},
            {"x": 1, "y": 1, "file": "logo.png"}]}]))
        r = json.loads(self.cli("check", d, "--json", ok=False).stdout)
        codes = [(i["path"], i.get("code")) for i in r["issues"]] if "issues" in r else r
        self.assertEqual(codes, [("titles[0].overlays[0]", "overlay_what"), ("titles[0].overlays[1]", "overlay_what"),
                                 ("titles[0].overlays[2].end", "overlay_time"), ("titles[0].overlays[3].w", "overlay_width")])

    def test_a_copied_title(self):
        d = self.folder()
        self.film(d, seconds=1)
        self.write(d, self.show([{"id": "t1", "source": "film.mp4", "transcode": False, "overlays": [{"x": 1, "y": 1, "text": "a"}]}]))
        r = self.cli("check", d, "--json", ok=False)
        self.assertIn("copy_changed", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
