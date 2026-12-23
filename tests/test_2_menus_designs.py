"""The designs: pictures found in the videos, and menus filled with them (DECISIONS §494)."""

import base64
import hashlib
import itertools
import json
import os
import re
import subprocess
import unittest
from unittest import mock

from oncemore import tools

from .engine20 import Case

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, "oncemore", "fonts")
with open(os.path.join(ROOT, "oncemore", "designs.json"), encoding="utf-8") as f:
    DESIGNS = [d["id"] for d in json.load(f)["designs"]]


def titles(n, name="Film {i}", **more):
    return [{"id": f"t{i}", "name": name.format(i=i), "source": "media/a.mp4", "chapters": [0], **more} for i in range(1, n + 1)]


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class Designed(Case):
    def made(self, ts, disc=None, film=None, **more):
        d = self.folder()
        (film or self.film)(d)
        self.write(d, {"version": 1, "disc": {"label": "T", "standard": "NTSC", "aspect": "16:9", **(disc or {})}, "titles": ts, "menus": [], **more})
        return d

    def film(self, d):
        self.video(os.path.join(d, "media", "a.mp4"), seconds=6)

    def scenes(self, path, *scenes, size="320x180", rate=25):
        """A film of scenes: (a source of ffmpeg's own and its filters, seconds)."""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        inputs = [x for s, sec in scenes for x in ("-f", "lavfi", "-t", sec, "-i", f"{s},scale={size.replace('x', ':')},fps={rate},format=yuv420p,setsar=1")]
        n = len(scenes)
        self.ffmpeg(*inputs, "-filter_complex", "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0", "-c:v", "libx264", "-g", rate, path)

    def grey(self, data_url):
        """The picture of an answer, a byte a pixel."""
        path = os.path.join(self.folder(), "seen.png")
        with open(path, "wb") as f:
            f.write(base64.b64decode(data_url.split(",", 1)[1]))
        return self.ffmpeg("-i", path, "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1")

    def set_of(self, d, menu="top"):
        return [m for m in self.read(d)["menus"] if m.get("design", {}).get("set") == menu]

    def ask(self, server, what, body, want=200):
        status, r = server.call("/api/" + what, "POST", body)[:2]
        self.assertEqual(status, want, r)
        return r

    def reached(self, d):
        """The titles the remote control gets to from the first menu."""
        p = self.read(d)
        menus, seen, titles, todo = {m["id"]: m for m in p["menus"]}, set(), set(), [p["menus"][0]["id"]]
        while todo:
            m = todo.pop()
            if m in seen:
                continue
            seen.add(m)
            for b in menus[m]["buttons"]:
                kind, _, to = b["action"].partition(":")
                if kind == "menu":
                    todo.append(to)
                elif kind in ("title", "chapter"):
                    titles.add(to.split(":")[0])
        return titles


class Pictures(Designed):
    DARK = ("color=black", 3)
    DULL = ("testsrc2,gblur=sigma=40", 3)
    SHARP = ("testsrc2", 3)
    OTHER = ("mandelbrot=start_scale=0.3:end_scale=0.29", 3)

    def test_a_still_is_sharp_and_lit_and_each_is_another_scene(self):
        d = self.made(titles(1), film=lambda d: self.scenes(os.path.join(d, "media", "a.mp4"), self.DARK, self.DULL, self.SHARP, self.DARK, self.OTHER, self.DARK))
        self.cli("design", "make", d, "--design", "postcards")
        got = self.set_of(d)[0]["design"]["pictures"]
        self.assertGreaterEqual(len(got), 2)
        for p in got[:2]:
            self.assertTrue(6 <= p["time"] <= 9 or 12 <= p["time"] <= 15, f"{p}: black, blurred or in the change of scenes")
        self.assertEqual({6 <= p["time"] <= 9 for p in got[:2]}, {True, False}, "the first two are one scene")
        for p in self.set_of(d)[0]["images"]:
            self.assertTrue(os.path.isfile(os.path.join(d, p["file"])))

    def test_every_title_is_looked_at_and_a_broken_one_drops_only_itself(self):
        def film(d):
            self.film(d)
            self.video(os.path.join(d, "media", "b.mp4"), seconds=4, picture="testsrc2", size="180x320")
            with open(os.path.join(d, "media", "a.mp4"), "rb") as f, open(os.path.join(d, "media", "c.mp4"), "wb") as g:
                data = f.read()
                g.write(data[:len(data) // 3] + b"\0" * (len(data) // 2))
        ts = titles(3)
        ts[1]["source"], ts[2]["source"] = "media/b.mp4", "media/c.mp4"
        d = self.made(ts[:2], film=film)
        self.cli("design", "make", d, "--design", "postcards")
        self.assertEqual({p["title"] for p in self.set_of(d)[0]["design"]["pictures"]}, {"t1", "t2"})
        r = self.ask(self.serve(d), "stills", {"project": dict(self.read(d), menus=[]), "quick": True})
        self.assertEqual(r["without"], [])
        self.assertLess(next(s["ratio"] for s in r["stills"] if s["title"] == "t2"), 1, "the upright film's shape")

    def test_the_app_shows_a_still_and_a_jpeg_of_the_project(self):
        d = self.made(titles(1))
        self.cli("design", "make", d, "--design", "programme")
        server, m = self.serve(d), self.set_of(d)[0]
        r = self.ask(server, "stills", {"project": self.read(d), "quick": True})
        s = r["stills"][0]
        for url in (f"/api/still?key={s['key']}&time={s['time']}&w=160&crop=0,0,0.5,0.5&token={server.app.token}",
                    f"/api/design_font?name=BebasNeue-Regular&token={server.app.token}"):
            status, data = server.call(url, token=False)
            self.assertEqual(status, 200, url)
        status, data = server.call(f"/api/adjusted?path={m['background']}&w=160&b=0.1")
        self.assertEqual((status, data[:4]), (200, b"\x89PNG"))
        self.assertEqual(server.call("/api/design_font?name=../designs")[0], 404)

    def test_the_picture_is_the_frame_at_its_time(self):
        """A joined, trimmed title: the written picture is the scene the disc plays at that time."""
        def film(d):
            self.scenes(os.path.join(d, "media", "a.mp4"), ("color=red", 4))
            self.scenes(os.path.join(d, "media", "b.mp4"), ("color=blue", 2), ("testsrc2", 4))
        t = {"id": "t1", "name": "Joined", "chapters": [0], "clips": [{"source": "media/a.mp4", "in": 1, "out": 3}, {"source": "media/b.mp4", "in": 1}]}
        d = self.made([t], film=film)
        self.cli("design", "make", d, "--design", "report")
        m = self.set_of(d)[0]
        self.assertGreaterEqual(m["design"]["pictures"][0]["time"], 3, "the only sharp scene begins at 3 s of the title")
        i = m["images"][0]["file"]
        raw = self.ffmpeg("-i", os.path.join(d, i), "-vf", "scale=8:8", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1")
        self.assertGreater(len({raw[k:k + 3] for k in range(0, len(raw), 3)}), 20, "one colour: another scene was written")


class Filled(Designed):
    LONG = "Rehearsal of the second movement with everybody who came on that rainy Sunday afternoon in the old hall by the river {i}"

    def filled(self, server, project, words, **more):
        return self.ask(server, "designs_fill", {"project": project, "pictures": [], "words": words, "picked": False, **more})["designs"]

    def test_every_design_fits_every_disc(self):
        d = self.made(titles(1))
        server = self.serve(d)
        shapes = [({"standard": s, "aspect": a}, None) for s in ("NTSC", "PAL") for a in ("4:3", "16:9")] + [({"format": "bluray"}, None)]
        names = {"en": "Film {i}", "ja": "第{i}部　くるみ割り人形とねずみの王様"}
        lengths = [("en", names["en"]), ("ja", names["ja"]), ("en", self.LONG)]
        for (disc, _), n, (lang, name) in itertools.product(shapes, (1, 2, 8, 30), lengths):
            if name == self.LONG and n == 30 and disc != {"standard": "PAL", "aspect": "4:3"}:
                continue            # (the slowest: in the tightest shape only)
            project = dict(self.read(d), disc={"label": "T", "standard": "NTSC", "aspect": "16:9", **disc}, titles=titles(n, name))
            tall = 576 if disc.get("standard") == "PAL" else 480
            for x in self.filled(server, project, {"heading": name.format(i=0)[:60], "sub": "2026", "lang": lang, "chapters": True}):
                where = f"{x['id']} {disc} {n} titles {lang} {name[:9]}"
                self.assertNotIn("error", x["set"], where)
                linked = set()
                for m in x["set"]["menus"]:
                    for page in range(1, m.get("pages", 1) + 1):
                        shown = [b for b in m["buttons"] if b.get("page", page) == page]
                        self.assertLessEqual(len(shown), 18, where)
                    for b in m["buttons"] + m.get("texts", []):
                        self.assertGreaterEqual(b["x"], 30, f"{where}: {b}")
                        self.assertLessEqual(b["x"], 690, f"{where}: {b}")
                        self.assertGreaterEqual(b["y"], 20, f"{where}: {b}")
                        self.assertLessEqual(b["y"] + b.get("size", 0), tall - 20, f"{where}: {b}")
                    linked |= {b["action"] for b in m["buttons"]}
                for i in range(1, n + 1):
                    self.assertTrue(n == 1 or f"title:t{i}" in linked, f"{where}: t{i} is on no menu")

    def test_a_heading_is_broken_between_its_words(self):
        # ("Winter fair" was "Winte" over "r fair": its lines are made as even as they can be, which went below the widest word)
        d = self.made(titles(2))
        server = self.serve(d)
        for disc, heading in itertools.product(({"aspect": "16:9"}, {"aspect": "4:3"}), ("Winter fair", "Graduation day", "Above the clouds", "ピアノ発表会 Internationale Musiktage")):
            project = dict(self.read(d), disc={"label": "T", "standard": "NTSC", **disc})
            for x in self.filled(server, project, {"heading": heading, "sub": "2026", "lang": "ja" if heading[0] == "ピ" else "en"}):
                for t in (t for m in x["set"]["menus"][:1] for t in m.get("texts", []) if t.get("role") == "heading" and not t.get("vertical")):
                    said, whole = (re.findall("[A-Z]+", w.upper()) for w in (t["text"], heading))
                    if t["text"].endswith("…"):
                        said, whole = said[:-1], whole[:len(said) - 1]
                    self.assertEqual(said, whole, f"{x['id']} {disc}: {t['text']!r}")

    def test_the_disc_takes_each_design_without_a_warning(self):
        # (letters that go under the line, one below the other: what lights of one may not reach the next)
        english = titles(3, "{i}. Gypsy jig, played by Peggy"), "Happy playing", "Springtime, Gyeongju", ["--lang", "en"]
        for aspect, n, (ts, heading, sub, more) in (
            ("16:9", 3, (titles(3, "第{i}部　花のワルツ"), "発表会", "第24回　2026年", [])),
            ("4:3", 9, (titles(9, "第{i}部　花のワルツ"), "発表会", "第24回　2026年", [])),
            ("16:9", 3, english), ("4:3", 3, english),
        ):
            d = self.made(ts, {"aspect": aspect})
            for design in DESIGNS:
                self.write(d, dict(self.read(d), menus=[]))
                self.cli("design", "make", d, "--design", design, "--heading", heading, "--sub", sub, *more)
                r = self.cli("validate", d, ok=None)
                bad = [line for line in (r.stdout + r.stderr).splitlines() if re.search(r"menu|font|button", line) and re.search(r"warn|error", line)]
                self.assertEqual(bad, [], f"{design} {aspect}")
                self.assertEqual(self.reached(d), {f"t{i}" for i in range(1, n + 1)}, f"{design} {aspect}")

    def test_words_can_be_read_over_any_picture(self):
        """The contrast of the words with what is behind them, in the picture the disc gets."""
        def film(d):
            self.scenes(os.path.join(d, "media", "a.mp4"), ("color=white,drawgrid=w=80:h=45:c=0xDDDDDD", 4), size="640x360")
        light = lambda c: sum(k * (v / 3294.6 if v <= 10 else ((v / 255 + .055) / 1.055) ** 2.4) for k, v in zip((.2126, .7152, .0722), c))
        d = self.made(titles(2, "Act {i}"), film=film)
        for design in DESIGNS:
            self.write(d, dict(self.read(d), menus=[]))
            self.cli("design", "make", d, "--design", design, "--heading", "Spring", "--sub", "May 2026")
            m = self.set_of(d)[0]
            bare = dict(self.read(d))
            bare["menus"] = [dict(x, texts=[], buttons=[dict(b, x=20 + 60 * i, y=10, size=14, label="I") for i, b in enumerate(x["buttons"])]) if x is m or x["id"] == m["id"] else x for x in bare["menus"]]
            self.write(d, bare)
            out = os.path.join(d, "bare.png")
            self.cli("preview-menu", d, "--menu", m["id"], "-o", out)
            s = self.probe(out)["streams"][0]
            w, h = s["width"], s["height"]
            raw = self.ffmpeg("-i", out, "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1")
            for t in m["texts"] + m["buttons"]:
                ink = light(bytes.fromhex(t.get("color", m["text_color"])[1:7]))
                size = t.get("size", 20)
                words = t.get("text") or t["label"]
                across = min(size * .4 * len(words), 300)
                left = t["x"] - (across if t.get("align") == "right" else across / 2 if t.get("align") == "center" else 0)
                worst = 99
                for x in range(int(left), int(left + across), 8):
                    for y in range(int(t["y"]), int(t["y"] + size), 4):
                        k = (min(h - 1, round(y * h / 480)) * w + max(0, min(w - 1, round(x * w / 720)))) * 3
                        back = light(raw[k:k + 3])
                        worst = min(worst, (max(ink, back) + .05) / (min(ink, back) + .05))
                self.assertGreaterEqual(worst, 2.9 if size >= 24 else 4.3, f"{design}: {words!r} over the picture")

    def test_a_light_sky_takes_dark_words_and_no_veil(self):
        def film(d):
            self.scenes(os.path.join(d, "media", "a.mp4"), ("testsrc2=s=640x360,drawbox=w=640:h=180:color=0xCFE2F2:t=fill,noise=alls=22", 4), size="640x360")
        d = self.made(titles(2, "Act {i}"), film=film)
        self.cli("design", "make", d, "--design", "horizon", "--heading", "Spring", "--sub", "May 2026")
        m = self.set_of(d)[0]
        self.assertEqual({t["color"][:7] for t in m["texts"]}, {"#16233F"})
        self.assertEqual([s for s in m.get("shapes", []) if s["y"] < 160 and s["h"] > 40], [], "a veil over the sky")

    def test_each_title_is_shown_before_one_is_shown_twice(self):
        def film(d):
            for name, *more in (("a", ("testsrc2", 3), ("mandelbrot=start_scale=0.3:end_scale=0.29", 3), ("smptehdbars", 3)), ("b", ("testsrc2,hflip,hue=s=0.2", 4)), ("c", ("testsrc2,vflip,negate,hue=s=0.2", 4))):
                self.scenes(os.path.join(d, "media", name + ".mp4"), *more)
        ts = titles(3)
        for t, name in zip(ts, "abc"):
            t["source"] = f"media/{name}.mp4"
        d = self.made(ts, film=film)
        self.cli("design", "make", d, "--design", "postcards")
        self.assertEqual({p["title"] for p in self.set_of(d)[0]["design"]["pictures"][:3]}, {"t1", "t2", "t3"})

    def test_a_film_that_is_soft_all_through_has_a_picture(self):
        def film(d):
            self.scenes(os.path.join(d, "media", "a.mp4"), ("testsrc2=s=640x360,gblur=sigma=7", 4), size="640x360")
        d = self.made(titles(1), film=film)
        self.cli("design", "make", d, "--design", "programme")
        self.assertEqual([p["title"] for p in self.set_of(d)[0]["design"]["pictures"]][:1], ["t1"])

    def test_a_list_of_one_does_not_say_its_name_twice(self):
        d = self.made(titles(1, "Summer"))
        self.cli("design", "make", d, "--design", "tracklist", "--lang", "en")
        m = self.set_of(d)[0]
        self.assertEqual([t["text"].lower() for t in m["texts"]], ["summer"])
        self.assertEqual([b["label"] for b in m["buttons"]], ["Play"])
        self.assertEqual(m["buttons"][0]["x"], m["texts"][0]["x"])

    def test_a_look_at_a_menu_is_what_the_disc_has_and_writes_nothing(self):
        d = self.made(titles(9, "Act {i}"))
        s = self.serve(d)
        before = sorted(os.path.join(b, f) for b, _, fs in os.walk(d) for f in fs if "cache" not in b)
        p = self.read(d)
        found = self.ask(s, "stills", {"project": p})["stills"]
        body = {"project": p, "design": "vow", "pictures": [{k: x[k] for k in ("title", "time", "score")} for x in found], "words": {"heading": "Spring", "lang": "en"}}
        seen = [self.grey(self.ask(s, "designs_look", {**body, "part": n})["image"]) for n in (0, 1)]
        self.assertNotEqual(*seen, "the second menu of the set is another picture")
        self.assertEqual(sorted(os.path.join(b, f) for b, _, fs in os.walk(d) for f in fs if "cache" not in b), before, "nothing is written into the project")
        self.assertEqual(self.read(d), p)
        made = self.ask(s, "designs_make", body)["project"]
        for n in (0, 1):
            as_made = self.grey(self.ask(s, "preview", {"project": made, "menu": made["menus"][n]["id"]})["image"])
            self.assertEqual(len(seen[n]), len(as_made))
            self.assertLess(max(abs(a - b) for a, b in zip(seen[n], as_made)), 3, "the look is the menu that is made")

    def test_a_row_stands_on_one_line(self):
        d = self.made([dict(titles(1)[0], id="t1", name="Play"), dict(titles(1)[0], id="t2", name="演目")])
        self.cli("design", "make", d, "--design", "curtain", "--heading", "A")
        p = self.read(d)
        row = p["menus"][0]["buttons"]
        self.assertGreaterEqual(len(row), 3)
        out = os.path.join(d, "o.png")
        self.cli("preview-menu", d, "--menu", p["menus"][0]["id"], "-o", out)
        s = self.probe(out)["streams"][0]
        raw, w = self.ffmpeg("-i", out, "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"), s["width"]
        ends = []
        for b in row[1:]:
            if re.fullmatch(r"[A-Za-zぁ-ん一-龠ァ-ンー]+", b["label"]):
                x0 = round(b["x"] * w / 720)
                ends.append(max(y for y in range(int(b["y"]) - 4, int(b["y"]) + 34) if max(raw[y * w + x0:y * w + x0 + 14]) > 150))
        self.assertGreaterEqual(len(ends), 2)
        self.assertLessEqual(max(ends) - min(ends), 2, f"{ends}: the words do not stand on one line")


class Changed(Designed):
    def own(self, d):
        """What a person may have set, in every menu."""
        return [(m["id"], [(b["id"], b.get("label"), b["action"]) for b in m["buttons"]], [t["text"] for t in m.get("texts", []) if t.get("role") != "number"]) for m in self.read(d)["menus"]]

    def test_a_change_keeps_words_and_buttons_and_goes_back(self):
        d = self.made(titles(3, "Act {i}"))
        self.cli("design", "make", d, "--design", "programme", "--heading", "Spring", "--sub", "May")
        p = self.read(d)
        p["menus"][0]["texts"].append({"text": "My own words", "x": 300, "y": 60, "size": 20, "color": "#FF0000"})
        p["menus"][0]["buttons"][0]["label"] = "Go!"
        self.write(d, p)
        a = DESIGNS[0]
        self.cli("design", "change", d, "--menu", "top", "--design", a)
        for b in DESIGNS[1:]:
            before, was = self.own(d), self.read(d)
            self.cli("design", "change", d, "--menu", "top", "--design", b)
            after = {m: (dict((i, (l, act)) for i, l, act in bs), ts) for m, bs, ts in self.own(d)}
            for m, bs, ts in before:
                for i, label, act in bs:
                    if i in after[m][0]:
                        self.assertEqual(after[m][0][i], (label, act), f"{a} to {b}")
                self.assertTrue(set(ts) - {""} <= set(after[m][1]) | {"Spring", "May"}, f"{a} to {b}: {ts} {after[m][1]}")
            mine = next(t for t in self.read(d)["menus"][0]["texts"] if t["text"] == "My own words")
            self.assertEqual((mine["x"], mine["y"], mine["color"]), (300, 60, "#FF0000"))
            self.assertIn(("Go!", "playall"), [(x["label"], x["action"]) for x in self.read(d)["menus"][0]["buttons"]])
            self.cli("design", "change", d, "--menu", "top", "--design", a)
            self.assertEqual(self.read(d), was, f"{a} to {b} and back")

    def test_a_menu_made_by_hand_gets_a_design(self):
        d = self.made(titles(2, "Act {i}"))
        p = self.read(d)
        p["menus"] = [{"id": "m", "background_color": "#000000", "shapes": [{"x": 0, "y": 0, "w": 100, "h": 100, "color": "#FF0000"}],
                       "texts": [{"text": "Mine", "x": 10, "y": 10, "size": 50}, {"text": "small", "x": 10, "y": 90, "size": 12}],
                       "buttons": [{"id": "x", "label": "One", "x": 60, "y": 300, "size": 20, "action": "title:t1"}, {"id": "y", "label": "Two", "x": 60, "y": 340, "size": 20, "action": "title:t2"}]}]
        self.write(d, p)
        self.cli("design", "change", d, "--menu", "m", "--design", "vow")
        m = self.read(d)["menus"][0]
        self.assertTrue(next(s for s in m["shapes"] if s["color"] == "#FF0000")["hidden"])
        self.assertEqual(next(t for t in m["texts"] if t["text"] == "Mine")["role"], "heading")
        self.assertEqual([(b["id"], b["label"], b["action"]) for b in m["buttons"][:2]], [("x", "One", "title:t1"), ("y", "Two", "title:t2")])

    def test_a_photoshop_menu_is_refused(self):
        d = self.made(titles(1))
        p = self.read(d)
        p["menus"] = [{"id": "m", "psd": "media/x.psd", "buttons": [{"id": "x", "label": "One", "x": 60, "y": 300, "size": 20, "action": "title:t1"}]}]
        r = self.ask(self.serve(d), "designs_change", {"project": p, "menu": "m", "design": "vow", "words": {"lang": "en"}, "only": True}, 422)
        self.assertEqual(r["error"]["code"] if isinstance(r.get("error"), dict) else r.get("code"), "design_psd")

    def test_a_pop_up_menu_with_dark_words_is_said(self):
        d = self.made(titles(1), {"format": "bluray"})
        self.cli("design", "make", d, "--design", "programme", "--heading", "Spring")
        p = self.read(d)
        p["titles"][0]["remote_menu"] = "top"
        for design, dark in (("vow", True), ("night", False)):
            r = self.ask(self.serve(d), "designs_change", {"project": p, "menu": "top", "design": design, "words": {"lang": "en"}})
            self.assertEqual("design_popup_dark" in [n["code"] for n in r["notes"]], dark, design)

    def test_a_pop_up_menu_that_shows_all_of_itself_has_its_paper(self):
        d = self.made(titles(1), {"format": "bluray"})
        self.cli("design", "make", d, "--design", "vow", "--heading", "Spring")
        p = self.read(d)
        p["titles"][0]["remote_menu"] = "top"
        s = self.serve(d)
        r = self.ask(s, "designs_change", {"project": p, "menu": "top", "popup": True, "words": {"lang": "en"}})
        self.assertNotIn("design_popup_dark", [n["code"] for n in r["notes"]])
        m = r["menus"][0]
        paper = m["shapes"][0]
        self.assertEqual((m["popup_shows"], paper["x"], paper["y"], paper["w"], paper["h"], paper["color"], paper["role"]),
                         ("all", 0, 0, 720, 480, m["background_color"][:7] + "E6", "panel"))
        # (it is the design's: another design takes it away, and brings its own)
        p["menus"] = r["menus"]
        for design, papers in (("report", 1), ("night", 0)):
            m = self.ask(s, "designs_change", {"project": p, "menu": "top", "design": design, "words": {"lang": "en"}})["menus"][0]
            self.assertEqual(sum(x["w"] == 720 and x["h"] == 480 and x["color"].endswith("E6") for x in m.get("shapes", [])), papers, design)

    def test_a_template_leaves_the_scenes_out(self):
        d = self.made(titles(1))
        self.cli("design", "make", d, "--design", "programme", "--heading", "Spring")
        self.assertTrue(self.set_of(d)[0]["design"]["pictures"])
        with mock.patch.dict(os.environ, ONCEMORE_TEMPLATES=os.path.join(self._home, "library", "templates")):
            server = self.serve(d)
        r = self.ask(server, "save_project_template", {"name": "Ours", "project": self.read(d)})
        at = os.path.join(self._home, "library", "templates", "projects", r["id"])
        kept = [os.path.join(b, f) for b, _, fs in os.walk(at) for f in fs if f.endswith(".json")]
        menus = []
        for k in kept:
            with open(k, encoding="utf-8") as f:
                menus += [m for m in json.load(f).get("menus") or [] if isinstance(m, dict) and "design" in m]
        self.assertEqual([("pictures" in m["design"], m["design"]["id"]) for m in menus], [(False, "programme")], f"{r} {kept}")

    def test_an_added_title_is_put_in_and_colours_stay(self):
        d = self.made(titles(2, "Act {i}"))
        self.cli("design", "make", d, "--design", "tracklist", "--heading", "Spring")
        p = self.read(d)
        p["titles"] = titles(3, "Act {i}")
        server = self.serve(d)
        r = self.ask(server, "designs_change", {"project": p, "menu": "top", "words": {"lang": "en", "colors": {"accent": "#00FF00"}}, "add": True, "write": True})
        top = r["project"]["menus"][0]
        self.assertIn("title:t3", [b["action"] for b in top["buttons"]])
        self.assertEqual(top["highlight_color"], "#00FF00")
        r = self.ask(server, "designs_change", {"project": r["project"], "menu": "top", "design": "tracklist", "words": {"lang": "en"}, "write": True})
        self.assertEqual(r["project"]["menus"][0]["highlight_color"], "#00FF00", "the colour chosen by hand is gone")
        r = self.ask(server, "designs_change", {"project": r["project"], "menu": "top", "design": "tracklist", "words": {"lang": "en"}, "reset_colors": True, "write": True})
        self.assertNotEqual(r["project"]["menus"][0]["highlight_color"], "#00FF00")


class Shipped(unittest.TestCase):
    def test_every_font_has_its_licence_and_checksum(self):
        with open(os.path.join(FONTS, "SOURCES.txt"), encoding="utf-8") as f:
            sources = f.read()
        fonts = sorted(x for x in os.listdir(FONTS) if x.endswith(".ttf"))
        self.assertGreaterEqual(len(fonts), 12)
        for x in fonts:
            with open(os.path.join(FONTS, x), "rb") as f:
                self.assertIn(hashlib.sha256(f.read()).hexdigest(), sources, x)
        with open(os.path.join(ROOT, "oncemore", "designs.json"), encoding="utf-8") as f:
            named = {x for d in json.load(f)["designs"] for part in d["fonts"].values() for x in part.values()}
        self.assertLessEqual({n + ".ttf" for n in named}, set(fonts))
        for x in (x for x in os.listdir(FONTS) if x.startswith("OFL")):
            with open(os.path.join(FONTS, x), encoding="utf-8") as f:
                self.assertIn("SIL OPEN FONT LICENSE", f.read().upper(), x)

    def test_the_mac_app_holds_them(self):
        with open(os.path.join(ROOT, "macos", "build_app.sh"), encoding="utf-8") as f:
            find = re.search(r'cd "\$ROOT" && (find oncemore .*? -print)\)', f.read(), re.S).group(1)
        held = subprocess.run(["bash", "-c", find], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
        self.assertLessEqual({f"oncemore/fonts/{x}" for x in os.listdir(FONTS)} | {"oncemore/designs.json"}, set(held))
        with open(os.path.join(ROOT, "macos", "Credits.html"), encoding="utf-8") as f:
            self.assertIn("Open Font License", f.read())

    def test_a_change_of_what_draws_a_menu_makes_the_disc_anew(self):
        """Every module `compose` draws with is part of the name a finished disc is kept under."""
        with open(os.path.join(ROOT, "rust", "src", "prodenv.rs"), encoding="utf-8") as f:
            signed = f.read()
        with open(os.path.join(ROOT, "rust", "src", "menu.rs"), encoding="utf-8") as f:
            self.assertIn("fades::", f.read())
        self.assertIn('include_str!("fades.rs")', signed)


if __name__ == "__main__":
    unittest.main()
