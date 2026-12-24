"""The colours of an HD video that does not say which they are (DECISIONS §500), on real files with the Rust engine: the
same patch, with and without the name of its colours, comes out the same on a disc, in a menu and in the app."""

import json
import os
import re
import time
import unittest
import urllib.parse

from .engine20 import ROOT, Case

RED = (192, 48, 32)
WANT = (190, 46, 31)            # what is left of it in a video's numbers


class Colours(Case):
    def patch(self, folder, name, size="1280x720", named=False, matrix="bt709", seconds=2, rate="30000/1001", extra=()):
        """A recording of one colour whose numbers are `matrix`'s; it says so only when `named`."""
        path = os.path.join(folder, name)
        say = matrix if named else "unknown"
        self.ffmpeg("-f", "lavfi", "-i", f"color=c=0x{'%02X%02X%02X' % RED}:s={size}:r={rate}:d={seconds}", "-f", "lavfi", "-i",
                    f"sine=d={seconds}:r=48000", "-vf",
                    f"format=rgb24,scale=out_color_matrix={matrix}:out_range=tv:flags=accurate_rnd,format=yuv420p,setparams=colorspace={say}",
                    "-c:v", "libx264", "-profile:v", "high", *extra, "-c:a", "ac3", path)
        self.assertEqual(self.probe(path)["streams"][0].get("color_space"), matrix if named else None)
        return path

    def seen(self, path, matrix=None, at=0.5):
        """The colour of a picture's middle: `matrix` for a video (as a player of that disc takes it)."""
        turn = f"scale=in_color_matrix={matrix}:in_range=tv:flags=accurate_rnd+full_chroma_int," if matrix else ""
        rgb = self.ffmpeg(*(("-ss", at) if at else ()), "-i", path, "-frames:v", 1, "-an", "-vf",
                          f"{turn}format=rgb24,crop=16:16", "-f", "rawvideo", "-")
        self.assertEqual(len(rgb), 768)
        return tuple(sum(rgb[k::3]) / 256 for k in range(3))

    def right(self, got, what=""):
        self.assertLessEqual(max(abs(a - b) for a, b in zip(got, WANT)), 4, f"{what}: {got}, not {WANT}")

    def wrong(self, got, what=""):
        self.assertGreater(max(abs(a - b) for a, b in zip(got, WANT)), 8, f"{what}: {got} is right already")

    def disc(self, folder, source, fmt, **env):
        """The disc's video made of the recording."""
        self.write(folder, {"version": 1, "disc": {"label": "RED", "standard": "NTSC", "aspect": "16:9"}, "menus": [],
                            "titles": [{"id": "t", "source": os.path.basename(source)}]})
        out = os.path.join(folder, "out")
        self.cli("build", folder, "-o", out, "--format", fmt, "--fast", **env)
        return os.path.join(out, *(("VIDEO_TS", "VTS_01_1.VOB") if fmt == "dvd" else ("BDMV", "STREAM", "00001.m2ts")))

    def test_untagged_hd_colours(self):
        for fmt, matrix in (("dvd", "smpte170m"), ("bluray", "bt709")):
            d = self.folder()
            plain, named = self.patch(d, "plain.mp4"), self.patch(d, "named.mp4", named=True)
            small = self.patch(d, "small.mp4", size="720x480", matrix="smpte170m")
            with self.subTest(format=fmt):
                self.right(self.seen(self.disc(d, plain, fmt), matrix), "names none")
                self.right(self.seen(self.disc(d, named, fmt), matrix), "names BT.709")
                self.right(self.seen(self.disc(d, small, fmt), matrix), "SD")
                self.wrong(self.seen(self.disc(d, plain, fmt, ONCEMORE_AS_1_6="1"), matrix), "as 1.6")

    def test_what_names_none(self):
        """Which recordings count: by the size they were coded in, not when RGB, and never as 1.6."""
        d = self.folder()
        self.patch(d, "hd.mp4"), self.patch(d, "named.mp4", named=True), self.patch(d, "sd.mp4", size="720x576")
        self.patch(d, "narrow.mp4", size="608x1080")
        self.ffmpeg("-f", "lavfi", "-i", "color=c=red:s=1280x720:d=1", "-c:v", "libx264rgb", os.path.join(d, "rgb.mp4"))
        self.ffmpeg("-display_rotation", 90, "-i", os.path.join(d, "hd.mp4"), "-c", "copy", os.path.join(d, "turned.mp4"))
        server = self.serve(d)
        got = {}
        for name in ("hd", "named", "sd", "narrow", "rgb", "turned"):
            status, info = server.call(f"/api/probe?path={name}.mp4")
            self.assertEqual(status, 200, info)
            got[name] = info.get("untagged_hd")
        self.assertEqual(got, {"hd": True, "named": None, "sd": None, "narrow": True, "rgb": None, "turned": True})

    def test_the_app_shows_them_right(self):
        """The frame (also of a video that names its colours: a JPEG has others), the adjusted frame, the saved frame, the
        preview's small copy."""
        d = self.folder({"version": 1, "disc": {"label": "RED", "standard": "NTSC", "aspect": "16:9"}, "menus": [], "titles": []})
        # (Matroska: no browser plays it as it is, so a small copy is made)
        path, named = self.patch(d, "plain.mkv"), self.patch(d, "named.mkv", named=True)
        server = self.serve(d)
        for name, film in (("frame", "plain"), ("frame", "named"), ("adjusted", "plain"), ("adjusted", "named")):
            status, picture = server.call(f"/api/{name}?path={film}.mkv&t=0.5&w=640")
            self.assertEqual(status, 200, picture)
            out = os.path.join(d, name + (".jpg" if picture[:2] == b"\xff\xd8" else ".png"))
            with open(out, "wb") as f:
                f.write(picture)
            self.right(self.seen(out, at=None), f"{name} of {film}")
        status, r = server.call("/api/export", "POST", {"kind": "frame", "path": "plain.mkv", "t": 0.5})
        self.assertEqual(status, 200, r)
        self.right(self.seen(os.path.join(d, r["path"]), at=None), "the saved frame")
        copies = {"plain": path, "named": named,
                  "small": self.patch(d, "small.mkv", size="720x480", matrix="smpte170m")}
        for name in copies:
            out = self.small_copy(server, name + ".mkv")
            v = self.probe(out)["streams"][0]
            self.assertEqual((v["height"], v.get("color_space")), (360, "smpte170m"), v)
            self.right(self.seen(out, "smpte170m"), f"the small copy of {name}")

    def small_copy(self, server, name):
        """The preview's small copy of a recording, as a file."""
        q = urllib.parse.urlencode({"path": name, "format": "mp4"})
        end = time.monotonic() + 60
        st = server.call(f"/api/proxy?{q}", "POST")[1]
        while st["state"] == "running" and time.monotonic() < end:
            time.sleep(0.05)
            st = server.call(f"/api/proxy?{q}", "POST")[1]
        self.assertEqual(st["state"], "ready", st)
        out = os.path.join(self.folder(), "copy.mp4")
        with open(out, "wb") as f:
            f.write(server.call(f"/api/proxy?{q}&token={server.app.token}")[1])
        return out

    def test_an_interlaced_copy_has_one_moment_a_picture(self):
        """A bar that moves sideways has sharp edges in the small copy: a picture is not made of both fields."""
        d = self.folder({"version": 1, "disc": {"label": "BAR", "standard": "NTSC", "aspect": "16:9"}, "menus": [], "titles": []})
        self.ffmpeg("-f", "lavfi", "-i", "color=black:s=1920x1080:r=60000/1001:d=2", "-f", "lavfi", "-i",
                    "color=white:s=200x1080:r=60000/1001:d=2", "-filter_complex",
                    "[0][1]overlay=x='100+mod(n,60)*24':y=0,interlace=scan=tff:lowpass=off,format=yuv420p", "-c:v", "libx264",
                    "-flags", "+ildct+ilme", "-x264-params", "tff=1", os.path.join(d, "bar.mkv"))
        self.assertIn(self.probe(os.path.join(d, "bar.mkv"))["streams"][0]["field_order"], ("tt", "tb"))
        copy = self.small_copy(self.serve(d), "bar.mkv")
        w, h = 640, 360
        grey = self.ffmpeg("-ss", 0.5, "-i", copy, "-frames:v", 1, "-vf", "format=gray", "-f", "rawvideo", "-")
        self.assertEqual(len(grey), w * h)
        row = grey[180 * w:181 * w]
        self.assertGreater(max(row), 200)
        # (24 pixels between two moments are 8 here, at each side of the bar; one picture's edge is a pixel or two)
        between = sum(60 < x < 195 for x in row)
        self.assertLess(between, 8, list(row))

    def test_a_menu_shows_them_right(self):
        """A menu's moving background, and a frame of it on the case's insert."""
        d = self.folder()
        self.patch(d, "plain.mp4", seconds=3)
        self.write(d, {"version": 1, "disc": {"label": "RED", "standard": "NTSC", "aspect": "16:9"},
                       "menus": [{"id": "main", "background_video": "plain.mp4", "duration": 2, "buttons": [
                           {"id": "b", "label": "Play", "x": 40, "y": 40, "action": "title:t"}]}],
                       "titles": [{"id": "t", "source": "plain.mp4"}]})
        out = os.path.join(d, "menu.png")
        self.cli("preview-menu", d, "--menu", "main", "-o", out)
        self.right(self.seen(out, at=None), "the menu")
        self.cli("print-files", d, "--only", "jacket", "-o", os.path.join(d, "exports"))
        pdf = [f for f in os.listdir(os.path.join(d, "exports")) if f.endswith(".pdf")]
        with open(os.path.join(d, "exports", pdf[0]), "rb") as f:
            data = f.read()
        m = re.search(rb"/Width (\d+) /Height (\d+) [^>]*/DCTDecode /Length (\d+) >>\nstream\n", data)
        with open(os.path.join(d, "jacket.jpg"), "wb") as f:
            f.write(data[m.end():m.end() + int(m[3])])
        # (a place of the insert's front without text: a tenth from its right and lower edge)
        w, h = int(m[1]), int(m[2])
        rgb = self.ffmpeg("-i", os.path.join(d, "jacket.jpg"), "-vf", f"format=rgb24,crop=16:16:{w - w // 20}:{h - h // 20}", "-f", "rawvideo", "-")
        self.right(tuple(sum(rgb[k::3]) / 256 for k in range(3)), "the insert")

    def test_the_report_of_a_tried_disc_shows_them_right(self):
        """A Blu-ray's film is HD whether it says so or not, and a JPEG has a DVD's colours; a 4K disc's HDR is turned into what a screen shows."""
        d = self.folder()
        self.patch(d, "plain.mp4", seconds=1)
        self.ffmpeg("-f", "lavfi", "-i", "color=c=gray:s=640x360:r=24000/1001:d=1,format=yuv420p10le,lutyuv=y=573:u=512:v=512,setparams=color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc",
                    "-c:v", "libx265", "-x265-params", "log-level=none", os.path.join(d, "bright.mkv"))
        for fmt, source in (("dvd", "plain.mp4"), ("bluray", "plain.mp4"), ("uhd", "plain.mp4"), ("uhd", "bright.mkv")):
            with self.subTest(fmt, source=source):
                self.write(d, {"version": 1, "disc": {"label": "RED", "standard": "NTSC", "aspect": "16:9", "bluray": {"end_black": 0}, "uhd": {"end_black": 0}}, "menus": [], "titles": [{"id": "t", "source": source}]})
                end = self.events("build", d, "-o", os.path.join(d, fmt + source), "--format", fmt, "--fast", "--try")[-1]
                found = [os.path.join(r, "t1-c1.jpg") for r, _, fs in os.walk(self.home()["ONCEMORE_CACHE"]) if os.path.basename(r) == end["tried"]["report"] and "t1-c1.jpg" in fs]
                self.assertEqual(len(found), 1, end["tried"])
                got = self.seen(found[0], at=None)
                if source == "plain.mp4":
                    self.right(got, fmt)
                else:                   # (the white of paper, 203 nits: as its numbers are it would be a dark grey, 143)
                    self.assertGreater(min(got), 175, got)

    def steps(self, folder, fmt, **env):
        return [e.get("message", "") for e in self.events("build", folder, "-o", os.path.join(folder, "out"), "--format", fmt, "--fast", **env)
                if e.get("step") == "encode"]

    def test_colour_key_only_untagged(self):
        """What 1.6 encoded is used again, but for a title whose colours come out otherwise now."""
        for name, fmt, again, make in (
                ("plain", "dvd", False, {}), ("named", "dvd", True, {"named": True}),
                ("small", "dvd", True, {"size": "720x480", "matrix": "smpte170m"}),
                ("copied", "bluray", True, {"size": "1920x1080", "rate": "24000/1001", "extra": (
                    "-level", "4.1", "-maxrate", "8M", "-bufsize", "8M", "-x264-params",
                    "bluray-compat=1:keyint=24:open-gop=0:slices=4:aud=1:nal-hrd=vbr")})):
            with self.subTest(name):
                d = self.folder()
                self.patch(d, name + ".mp4", **make)
                title = {"id": "t", "source": name + ".mp4"}
                if name == "copied":
                    title["transcode"] = False
                self.write(d, {"version": 1, "disc": {"label": "RED", "standard": "NTSC", "aspect": "16:9"}, "menus": [], "titles": [title]})
                first = self.steps(d, fmt, ONCEMORE_AS_1_6="1")
                self.assertFalse(any("(cached)" in x for x in first), first)
                then = self.steps(d, fmt)
                self.assertEqual(any("(cached)" in x for x in then), again, then)
                self.assertTrue(any("(cached)" in x for x in self.steps(d, fmt)))

    # a function of the engine that scales pictures, and why it need not ask what the colours of a video are
    DRAWN = "it reads pictures that oncemore has drawn, or still ones"
    STILLS = "what is before it, stills::pre, asks"
    NO_VIDEO = {
        "bdmenu.rs": {"encode_menu": DRAWN},
        "encode.rs": {"tone_map_filter": "HDR names its colours"},
        "linkfx.rs": {"render": DRAWN},
        "menu.rs": dict.fromkeys(("squeeze", "image_mask", "turned_mask", "masked", "encode", "preview", "soft_edges"), DRAWN),
        "psdmenu.rs": {"composite": DRAWN, "import_psd": DRAWN},
        "reopen/menus.rs": {"alive": "it looks whether a menu's film moves; no picture is kept"},
        "scenes.rs": {"detect": "it looks for cuts; no picture is kept"},
        "slideshow.rs": {"framed": DRAWN},
        "stills.rs": {"aside": STILLS, "fitted": STILLS, "look": STILLS, "look_file": DRAWN},
        "subtitles.rs": {"filter": DRAWN, "image_rgba": DRAWN},
        "titleoverlay.rs": {"drawing": DRAWN, "graph": DRAWN},
        "tried/pictures.rs": {"draw": "it reads a disc, whose colours go by its size and its own list, whatever the film says"},
        "uhd.rs": {"menu_steps": DRAWN, "overlay": DRAWN, "range_step": "fit_parts calls it, after untagged"},
        "web.rs": {"join_parts": "it joins what oncemore has encoded, which names its colours"},
        "work.rs": {"scale_png": DRAWN, "video": DRAWN},
        "gui/finalcheck.rs": {"spots": "it looks for black and still parts; no picture is kept"},
        "gui/run.rs": {"sim_drawn": DRAWN},
        "gui/menus.rs": {"still": STILLS},
        "testdisc.rs": {"init": "it draws its videos itself"},
    }

    def test_every_video_chain_knows_colours(self):
        """A new chain that makes pictures from a person's video begins with encode::untagged (or goes through fit_filter);
        one that never reads such a video is put into NO_VIDEO with the reason."""
        silent = {f: sorted(k for k, asks in fns.items() if not asks) for f, fns in self.chains().items()}
        self.assertEqual({f: v for f, v in silent.items() if v}, {f: sorted(v) for f, v in self.NO_VIDEO.items()})
        asks = {f"{f}:{k}" for f, fns in self.chains().items() for k, v in fns.items() if v}
        self.assertLessEqual({"encode.rs:fit_parts", "encode.rs:extract_thumbnail", "menu.rs:compose", "menu.rs:thumbnails",
                              "printables.rs:background", "gui/run.rs:frame", "gui/run.rs:adjusted", "gui/run.rs:copy_filter",
                              "gui/media.rs:export"}, asks)

    def chains(self):
        """{file: {function: whether it asks}} of every function with a scale= in it."""
        got = {}
        src = os.path.join(ROOT, "rust", "src")
        for r, _, fs in os.walk(src):
            for f in fs:
                if not f.endswith(".rs") or f.startswith("parity"):
                    continue
                with open(os.path.join(r, f), encoding="utf-8") as s:
                    text = s.read().split("\n#[cfg(test)]")[0]
                parts = re.split(r"(?m)^\s*(?:pub(?:\([a-z]+\))? )?fn (\w+)", text)
                for name, body in zip(parts[1::2], parts[2::2]):
                    if re.search(r'"[^"\n]*\bscale=(?!sqrt)', body):
                        asks = "untagged(" in body or "fit_filter(" in body
                        got.setdefault(os.path.relpath(os.path.join(r, f), src), {})[name] = asks
        return got


if __name__ == "__main__":
    unittest.main()
