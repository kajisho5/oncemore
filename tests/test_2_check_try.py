"""The disc is tried before it is burned (2.0, check; rust/src/tried/): a disc that is right is never said to be wrong,
and each thing that is broken on purpose is found, at the title, menu and button it is at."""

import base64
import glob
import json
import os
import re
import shutil
import struct
import subprocess
import unittest

from . import bluray_sim, check_kinds
from .engine20 import Case

LIBBLURAY = bluray_sim.load_library()
WORKED_OUT = "was not worked out"


class Try(Case):
    #: one folder with the recordings for the class
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if cls.engine is None:
            raise unittest.SkipTest("needs the Rust engine")
        import tempfile
        cls.media = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-2-media-"))
        cls.addClassCleanup(shutil.rmtree, cls.media, True)
        check_kinds.media(cls.media, cls.ffmpeg)

    def tried(self, *args):
        r = subprocess.run([self.engine, "tried", *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout[:500] + r.stderr[-2000:])
        return json.loads(r.stdout)

    def project(self, data, name="p"):
        path = os.path.join(self.media, f"{name}.oncemore.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return path

    def build(self, data, *args, name="p", ok=True):
        """(the project, the image, what the build said at its end)"""
        p, iso = self.project(data, name), os.path.join(self.folder(), "out.iso")
        return p, iso, self.events("iso", p, "-o", iso, "--fast", "--try", *args, ok=ok)[-1]

    def report(self, iso, project=None, *args):
        more = ["--project", project] if project else []
        return self.events("try", iso, *more, *args, ok=None)[-1]

    @staticmethod
    def said(items):
        return [f"{i['code']}: {i['say']['en']}" for i in items]

    # -- a disc changed on purpose
    def changed(self, iso, change):
        """A copy of the image that `change(bytes, {file: (place, size)})` broke."""
        bad = os.path.join(self.folder(), "bad.iso")
        with open(iso, "rb") as f:
            data = bytearray(f.read())
        change(data, {f["path"].split("/", 1)[1]: (f["places"][0][0], f["size"]) for f in self.tried("files", iso)["files"] if f["places"]})
        with open(bad, "wb") as f:
            f.write(data)
        return bad

    @staticmethod
    def packs(data, place):
        at, size = place
        return range(at, at + size, 2048)

    @staticmethod
    def is_nav(p):
        return p[14:18] == b"\0\0\1\xbb" and p[38:42] == b"\0\0\1\xbf"

    def buttons(self, data, place, change):
        """`change(k)` for the first of the buttons (18 bytes each, from k on) in every navigation pack that shows some."""
        for p in self.packs(data, place):
            if self.is_nav(data[p:p + 64]) and data[p + 45 + 96 + 17]:
                change(p + 45 + 142)

    # the clock of the pack at p, in 90 kHz: 32..30, 29..15, 14..0 with marker bits between
    @staticmethod
    def clock(data, p):
        b = data[p + 4:p + 10]
        return (b[0] >> 3 & 7) << 30 | (b[0] & 3) << 28 | b[1] << 20 | (b[2] >> 3) << 15 | (b[2] & 3) << 13 | b[3] << 5 | b[4] >> 3

    @staticmethod
    def set_clock(data, p, n):
        data[p + 4:p + 9] = bytes([0x44 | (n >> 30 & 7) << 3 | n >> 28 & 3, n >> 20 & 255, (n >> 15 & 31) << 3 | 4 | n >> 13 & 3,
                                   n >> 5 & 255, (n & 31) << 3 | data[p + 8] & 7])

    def hurry(self, data, place, count=100):
        """`count` packs of the first title's film come one right after another: more than a player holds (64)."""
        packs = list(self.packs(data, place))
        k = len(packs) // 4
        end = self.clock(data, packs[k + count])
        for i in range(count):
            self.set_clock(data, packs[k + i], end - (count - i))


class NoFalseAlarm(Try):
    def right(self, name, bluray):
        data = check_kinds.project(name, bluray)
        p, iso, end = self.build(data, name=f"{name}-{'bd' if bluray else 'dvd'}")
        tried = end["tried"]
        self.assertTrue(tried.get("report"), tried)
        self.assertEqual((tried["faults"], tried["first"]), (0, None))
        again = self.report(iso, p, "--every-picture")
        self.assertEqual(self.said(again["faults"]), [])
        # nothing is left open but what oncemore says it leaves open
        open_ = [u["say"]["en"] for u in again["unseen"] if WORKED_OUT in u["say"]["en"]]
        self.assertEqual([u for u in open_ if "Resume" not in u], [])
        ids = {t["id"]: t for t in again["titles"]}
        self.assertEqual(set(ids), {t["id"] for t in data["titles"]})
        for t in ids.values():
            self.assertTrue(t["last_picture"], t)
            self.assertTrue(all(c["picture"] for c in t["chapters"]), t)
        self.assertEqual({m["id"].split("~")[0] for m in again["menus"]} - {f"chapters_{t}" for t in ids}, {m["id"] for m in data["menus"]})
        states = {b["state"] for m in again["menus"] for b in m["buttons"]}
        self.assertLessEqual(states, {"right"}, again["menus"])
        alone = self.report(iso)
        self.assertEqual(self.said(alone["faults"]), [])
        self.assertFalse(alone["compared"])
        return again


def one(name, bluray):
    def test(self):
        self.right(name, bluray)
    return test


for _name in check_kinds.PROJECTS:
    for _bluray in (False, True):
        if _name not in (check_kinds.DVD_ONLY if _bluray else check_kinds.BLURAY_ONLY):
            setattr(NoFalseAlarm, f"test_{'bluray' if _bluray else 'dvd'}_{_name}", one(_name, _bluray))


class Examples(Try):
    """The projects of examples/, with recordings of a few seconds in place of their own."""

    def example(self, data):
        for t in data["titles"]:
            t["source"] = "a.mp4"
            t["chapters"] = [2 * k for k in range(len(t.get("chapters") or [0]))]
        for m in data["menus"]:
            if m.get("background"):
                m["background"] = "s0.png"
        for bluray in (False, True):
            data["disc"]["format"] = "bluray" if bluray else "dvd"
            _, _, end = self.build(data)
            self.assertEqual((end["tried"].get("faults"), end["tried"].get("first")), (0, None), end["tried"])

    def read_example(self, *path):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", *path), encoding="utf-8") as f:
            return f.read()

    def test_basic(self):
        self.example(json.loads(self.read_example("basic", "project.oncemore.json")))

    def test_batch(self):
        head, row = self.read_example("batch", "sessions.csv").splitlines()[:2]
        text = self.read_example("batch", "project.oncemore.json")
        for k, v in zip(head.split(","), row.split(",")):
            text = text.replace("{{%s}}" % k, v)
        self.example(json.loads(text))

    def test_request(self):
        request = json.loads(self.read_example("request", "request.json"))
        d = self.folder()
        os.makedirs(os.path.join(d, "media"))
        shutil.copy(os.path.join(self.media, "a.mp4"), os.path.join(d, "media", "day1.mp4"))
        shutil.copy(os.path.join(self.media, "a.srt"), os.path.join(d, "media", "day1.en.srt"))
        for c, at in zip(request["titles"][0]["chapters"], (0, 2, 4)):
            c["time"] = at
        with open(os.path.join(d, "request.json"), "w", encoding="utf-8") as f:
            json.dump(request, f)
        made = self.events("request", os.path.join(d, "request.json"), cwd=d)[-1]
        self.assertTrue(made["ok"], made)
        end = self.events("iso", "--request", os.path.join(d, "request.json"), "--confirm", made["confirm"], "-o",
                          os.path.join(d, "o.iso"), "--fast", "--try", cwd=d)[-1]
        self.assertEqual((end["tried"].get("faults"), end["tried"].get("first")), (0, None), end["tried"])

    def test_a_recital(self):
        """Chapters with names and the menu of them, as `oncemore chapters --write` puts them in."""
        names = ["Opening", "Team A", "Team B"]
        self.example({"version": 1, "disc": check_kinds.disc(first_play="menu:program"),
                      "titles": [{"id": "show", "source": "a.mp4", "chapters": names, "end_action": "menu:program"}],
                      "menus": [{"id": "program", "background_color": "#203040",
                                 "buttons": check_kinds.col([(f"c{k}", f"chapter:show:{k}") for k in (1, 2, 3)])}]})

    def test_a_card_for_a_player(self):
        p = self.project(check_kinds.project("pal", True))
        out = self.folder()
        end = self.events("build", p, "-o", out, "--format", "avchd", "--fast", "--try")[-1]
        self.assertEqual((end["tried"].get("faults"), end["tried"].get("first")), (0, None), end["tried"])

    def test_card_with_work_beside_it(self):
        p = self.project(check_kinds.project("pal", True))
        out = self.folder()
        self.events("build", p, "-o", out, "--format", "avchd", "--fast", "--keep-work")
        self.assertEqual(self.said(self.report(out, p)["faults"]), [])
        with open(os.path.join(out, "PRIVATE", "AVCHD", "BDMV", "TOOLONGNAME.TXT"), "wb") as f:
            f.write(b"test")
        self.assertIn("TOOLONGNAME", str(self.report(out, p)["faults"]))


class Broken(Try):
    """One thing broken in a disc that is right."""

    DATA = {"version": 1, "disc": check_kinds.disc(first_play="menu:m"),
            "titles": [{"id": "one", "name": "The first", "source": "a.mp4", "chapters": [0, 2, 4], "end_action": "menu:m"},
                       {"id": "two", "source": "b.mp4", "end_action": "stop"}],
            "menus": [{"id": "m", "background_color": "#203040", "buttons": [
                check_kinds.btn("p", "title:one", 60, 60), check_kinds.btn("q", "title:two", 60, 140)]}]}

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        me = cls("found")
        cls.made = {}
        for bluray in (False, True):
            data = json.loads(json.dumps(cls.DATA))
            data["disc"]["format"] = "bluray" if bluray else "dvd"
            name = "bd" if bluray else "dvd"
            path = me.project(data, name)
            iso = os.path.join(cls.media, f"{name}.iso")
            env = dict(os.environ, HOME=cls.media, ONCEMORE_CONFIG=cls.media + "/config", ONCEMORE_CACHE=cls.media + "/cache")
            r = subprocess.run([cls.engine, "cli", "iso", path, "-o", iso, "--fast", "--json"], env=env, capture_output=True, text=True)
            if r.returncode:
                raise AssertionError(r.stdout + r.stderr)
            cls.made[name] = (path, iso)

    def found(self, kind, change, *args):
        """The faults of a copy that `change(bytes, {file: (place, size)})` broke."""
        path, iso = self.made[kind]
        return self.faults(self.changed(iso, change), path, *args)

    def faults(self, bad, path, *args):
        r = self.report(bad, path, *args)
        self.assertTrue(r["faults"], r["line"])
        return r, [(x["code"], x["at"]) for x in r["faults"]]

    # -- the navigation
    def test_a_button_leads_to_another_title(self):
        def swap(data, at):
            def two(k):
                a, b = k + 10, k + 28                                       # (the commands of buttons 1 and 2)
                data[a:a + 8], data[b:b + 8] = data[b:b + 8], data[a:a + 8]
            self.buttons(data, at["VTS_01_0.VOB"], two)
        r, codes = self.found("dvd", swap)
        self.assertIn(("try_wrong_place", {"menu": "m", "button": "p"}), codes)
        self.assertEqual(r["faults"][0]["say"]["en"],
                         'Menu "m", button "P": pressed Enter. Should come: The first. Came: two.')
        self.assertIn("メニュー「m」", r["faults"][0]["say"]["ja"])
        self.assertEqual([b["state"] for b in r["menus"][0]["buttons"]], ["wrong", "wrong"])

    def test_another_button_is_lit(self):
        def stay(data, at):
            self.buttons(data, at["VTS_01_0.VOB"], lambda k: data.__setitem__(k + 7, 1))      # (button 1: Down stays on it)
        r, codes = self.found("dvd", stay)
        self.assertIn(("try_wrong_light", {"menu": "m", "button": "p"}), codes)
        self.assertIn('Menu "m", button "P": pressed the down arrow. Should come: menu "m", button "Q". Came: menu "m", button "P".',
                      [x["say"]["en"] for x in r["faults"]])

    def test_a_button_leads_to_nothing(self):
        def nowhere(data, at):
            self.buttons(data, at["VTS_01_0.VOB"],
                         lambda k: data.__setitem__(slice(k + 10, k + 18), bytes.fromhex("3003000000630000")))     # (title 99 of the set)
        r, codes = self.found("dvd", nowhere)
        self.assertIn(("try_no_place", {"menu": "m", "button": "p"}), codes)
        self.assertEqual({b["id"]: b["state"] for b in r["menus"][0]["buttons"]}, {"p": "wrong", "q": "right"})

    def test_a_button_chooses_another_sound(self):
        p, iso, _ = self.build(check_kinds.project("angles"), name="angles-other")

        def first(data, at):
            second, k = bytes.fromhex("5100008100000000"), at["VTS_01_0.VOB"][0]
            while (k := data.find(second, k, sum(at["VTS_01_0.VOB"]))) >= 0:
                data[k:k + 8] = bytes.fromhex("5100008000000000")
        r, codes = self.faults(self.changed(iso, first), p)
        self.assertIn(("try_wrong_stream", {"menu": "m", "button": "s"}), codes)
        self.assertIn("Should be chosen: sound 2. The disc has sound 1.", " ".join(self.said(r["faults"])))

    def test_a_title_never_ends(self):
        def loop(data, at):
            chain = self.tried("dvd", self.made["dvd"][1])["sets"][0]["chains"][0]["chain"]
            post = bytes.fromhex("".join(c["raw"] for c in chain["post"]))
            for f in ("VTS_01_0.IFO", "VTS_01_0.BUP"):
                k = data.index(post, at[f][0], sum(at[f]))
                data[k:k + 8] = bytes.fromhex("0001000000000001")          # (go to command 1, this one)
        r, codes = self.found("dvd", loop)
        self.assertIn(("try_no_end", {"title": "one"}), codes)

    def test_a_blu_rays_button_leads_to_another_title(self):
        def swap(data, at):
            k, n = at["MovieObject.bdmv"]
            for k in (at["MovieObject.bdmv"][0], at["BACKUP/MovieObject.bdmv"][0]):
                part = bytes(data[k:k + n])
                one, two = (part.index(bytes.fromhex("22800000%08x" % v)) for v in (1, 2))
                data[k + one + 4:k + one + 8], data[k + two + 4:k + two + 8] = struct.pack(">I", 2), struct.pack(">I", 1)
        r, codes = self.found("bd", swap)
        self.assertIn(("try_wrong_place", {"menu": "m", "button": "p"}), codes)

    def test_a_chapter_beside_a_picture_to_jump_to(self):
        def move(data, at):
            for f in ("PLAYLIST/00001.mpls", "BACKUP/PLAYLIST/00001.mpls"):
                k = at[f][0]
                marks = k + struct.unpack_from(">I", data, k + 12)[0]
                second = marks + 6 + 14 + 4                                 # (length, count; 14 bytes a mark; its time)
                struct.pack_into(">I", data, second, struct.unpack_from(">I", data, second)[0] + 9000)
        _, codes = self.found("bd", move)
        self.assertIn(("try_key_frame", {"title": "one", "chapter": 2}), codes)

    # -- the film
    def silence(self, data, place, kinds):
        """packs of the second half of the last title set's film turned into stuffing"""
        packs = [p for p in self.packs(data, place) if data[p + 14:p + 18] == b"\0\0\1\xbd"]
        for p in packs[len(packs) // 2:]:
            data[p + 17] = 0xBE

    def test_the_sound_ends_early(self):
        r, codes = self.found("dvd", lambda data, at: self.silence(data, at["VTS_01_1.VOB"], b""))
        self.assertIn("try_sound_end", [c for c, _ in codes])

    def test_the_last_pictures_are_missing(self):
        def cut(data, at):
            packs = list(self.packs(data, at["VTS_01_1.VOB"]))
            last = [k for k, p in enumerate(packs) if self.is_nav(data[p:p + 64])][-2]
            for p in packs[last:]:
                if data[p + 14:p + 18] == b"\0\0\1\xe0":
                    data[p + 17] = 0xBE
        _, codes = self.found("dvd", cut)
        self.assertIn(("try_last_picture", {"title": "two"}), codes)

    def test_a_sound_is_announced_and_not_there(self):
        def dvd(data, at):
            for p in self.packs(data, at["VTS_01_1.VOB"]):
                k = p + 14 + 9 + data[p + 14 + 8]
                if data[p + 14:p + 18] == b"\0\0\1\xbd" and data[k] == 0x80:
                    data[k] = 0x87
        _, codes = self.found("dvd", dvd)
        self.assertIn(("try_missing_track", {"title": "one"}), codes)

        def bluray(data, at):
            place, size = at["STREAM/00001.m2ts"]
            for k in range(place, place + size, 192):
                if (data[k + 5] & 31, data[k + 6]) == (0x11, 0):
                    data[k + 6] = 9
        _, codes = self.found("bd", bluray)
        self.assertIn(("try_missing_track", {"title": "one"}), codes)

    def test_data_that_comes_too_fast(self):
        r, codes = self.found("dvd", lambda data, at: self.hurry(data, at["VTS_01_1.VOB"]))
        self.assertIn("try_rate", [c for c, _ in codes])
        self.assertIn("the most a DVD allows is 10.08", " ".join(self.said(r["faults"])))

    def test_more_than_a_disc_holds(self):
        path, iso = self.made["dvd"]
        big = os.path.join(self.folder(), "big.iso")
        shutil.copy(iso, big)
        os.truncate(big, 9_000_000_000)                                     # (nothing is written: the file has a hole)
        r, codes = self.faults(big, path)
        self.assertEqual(codes, [("try_too_big", {})])
        self.assertIn("where the second layer begins", " ".join(self.said(r["unseen"])))

    def test_a_damaged_pack(self):
        def hurt(data, at):
            p = at["VTS_01_1.VOB"][0] + 2048 * 20
            data[p:p + 2048] = bytes(2048)
        r, codes = self.found("dvd", hurt)
        self.assertIn("try_broken", [c for c, _ in codes])
        self.assertRegex(" ".join(self.said(r["faults"])), r"VTS_01_1\.VOB is damaged at 0\.0 MB")

    def test_a_damaged_packet_of_a_blu_ray(self):
        def hurt(data, at):
            p = at["STREAM/00001.m2ts"][0] + 192 * 500
            data[p:p + 192 * 32] = bytes(192 * 32)
        _, codes = self.found("bd", hurt)
        self.assertIn("try_broken", [c for c, _ in codes])

    def test_data_that_comes_too_late(self):
        def late(data, at):
            packs = [p for p in self.packs(data, at["VTS_01_1.VOB"]) if data[p + 14:p + 18] == b"\0\0\1\xe0" and data[p + 21] & 0x80]
            p = packs[len(packs) // 2]
            self.set_clock(data, p, self.clock(data, p) + 5 * 90000)
        _, codes = self.found("dvd", late)
        self.assertIn("try_late", [c for c, _ in codes])

    def test_a_picture_that_cannot_be_decoded(self):
        """Only with --every-picture: the packs are whole, what is in them is not."""
        def hurt(data, at):
            packs = [p for p in self.packs(data, at["VTS_01_1.VOB"]) if data[p + 14:p + 18] == b"\0\0\1\xe0"]
            for p in packs[len(packs) // 2:len(packs) // 2 + 6]:
                data[p + 400:p + 1800] = b"\xff" * 1400
        _, codes = self.found("dvd", hurt, "--every-picture")
        self.assertIn("try_broken", [c for c, _ in codes])

    def test_the_film_a_build_noted(self):
        """What is noted of an encoded file is found in its own title, and in no other."""
        iso = self.made["dvd"][1]
        packs = sum(f["size"] for f in self.tried("files", iso)["files"] if f["path"].endswith("VTS_01_1.VOB"))
        files = sorted(glob.glob(self.media + "/cache/**/*.mpg", recursive=True), key=os.path.getsize, reverse=True)
        cut = next({1: a, 2: b} for k, a in enumerate(files) for b in files[k + 1:] if os.path.getsize(a) + os.path.getsize(b) == packs)
        clip = {}
        bd = self.made["bd"][1]
        with open(bd, "rb") as f:
            for x in self.tried("files", bd)["files"]:
                n = re.fullmatch(r"BDMV/STREAM/0000([12])\.m2ts", x["path"])
                if n:
                    clip[int(n[1])] = os.path.join(self.folder(), n[0].replace("/", "-"))
                    with open(clip[int(n[1])], "wb") as out:
                        for at, length in x["places"]:
                            f.seek(at)
                            out.write(f.read(length))
        for image, made in ((iso, cut), (bd, clip)):
            for k in (1, 2):
                own, other = self.tried("film", image, made[k], k), self.tried("film", image, made[k], 3 - k)
                self.assertGreater(own["asked"], 5)
                self.assertEqual(own["found"], own["asked"])
                self.assertLess(other["found"], other["asked"] // 2)

    # -- the files
    def test_the_lists_of_files(self):
        def name(data, at):
            i = data.index(b"VTS_01_1.VOB;1")
            data[i:i + 14] = b"VTS_01_9.VOB;1"
        r, codes = self.found("dvd", name)
        self.assertIn("try_file_system", [c for c, _ in codes])

        def spare(data, at):
            data[at["VTS_01_0.BUP"][0] + 100] ^= 1
        r, codes = self.found("dvd", spare)
        self.assertIn("VTS_01_0.BUP is not the same as", " ".join(self.said(r["faults"])))

    def test_a_project_that_asks_for_something_else(self):
        path, iso = self.made["dvd"]
        data = json.loads(json.dumps(self.DATA))
        data["disc"]["format"] = "dvd"
        data["titles"][0]["end_action"] = "title:two"
        data["titles"][1]["source"] = "a.mp4"
        r = self.report(iso, self.project(data, "other"))
        codes = [(x["code"], x["at"]) for x in r["faults"]]
        self.assertIn(("try_wrong_place", {"title": "one"}), codes)
        self.assertIn(("try_length", {"title": "two"}), codes)


class NoFault(Try):
    """What the project asks for, and what came with a copied title: said, and nothing is stopped by it."""

    def test_what_the_project_asks_for(self):
        for bluray in (False, True):
            data = {"version": 1, "disc": check_kinds.disc(first_play="title:one", title_key="menu:m", format="bluray" if bluray else "dvd"),
                    "titles": [{"id": "one", "source": "b.mp4", "end_action": "title:one"}, {"id": "two", "source": "c.mp4", "end_action": "stop"}],
                    "menus": [{"id": "m", "background_color": "#203040",
                               "buttons": [check_kinds.btn("s", "audio:1"), check_kinds.btn("o", "subtitle:off", 60, 120)]}]}
            with self.subTest(bluray=bluray):
                p, iso, end = self.build(data, name=f"asked-{bluray}")
                self.assertEqual(end["tried"]["faults"], 0)
                r = self.report(iso, p)
                notes = {n["code"]: n for n in r["notes"]}
                self.assertEqual({c: notes[c]["at"] for c in ("try_loops", "try_no_way_out", "try_unreached")},
                                 {"try_loops": {"title": "one"}, "try_no_way_out": {"menu": "m"}, "try_unreached": {"title": "two"}})
                self.assertEqual(notes["try_loops"]["say"]["en"], "One starts again by itself for ever, as the project asks.")
                self.assertEqual(notes["try_no_way_out"]["say"]["ja"], "メニュー「m」：リモコンのメニューキーでしか出られません。")
                # without the project nobody knows what it asked for
                alone = self.report(iso)
                said = " ".join(self.said(alone["notes"]))
                self.assertIn("Not compared with a project", said)
                self.assertIn("starts again by itself for ever.", said)
                self.assertNotIn("as the project asks", said)

    def test_a_menu_with_a_way_out_is_none_of_them(self):
        p, iso, _ = self.build(check_kinds.project("pal"))
        codes = [n["code"] for n in self.report(iso, p)["notes"]]
        self.assertFalse({"try_loops", "try_no_way_out", "try_unreached"} & set(codes), codes)

    def test_a_copied_title_that_breaks_a_rule(self):
        p, iso, _ = self.build(check_kinds.project("copied"), name="copied-fast")
        r = self.report(self.changed(iso, lambda data, at: self.hurry(data, at["VTS_01_1.VOB"])), p)
        self.assertEqual(self.said(r["faults"]), [])
        # (each rule it breaks, though all have the one code)
        said = [n["say"]["en"] for n in r["notes"] if n["code"] == "try_copied"]
        for what in (r"Mbit/s; the most a DVD allows is 10\.08\.", r"data comes after the moment it is needed\."):
            self.assertRegex("\n".join(said), rf"t1 was copied as it is\. .*{what} Many players take it; some may not\.")


class Report(Try):
    def test_the_report_is_a_page_by_itself(self):
        p, iso, end = self.build(check_kinds.project("pal"))
        page = os.path.join(self.folder(), "report.html")
        r = self.cli("try", iso, "--project", p, "--save", page)
        self.assertIn("The disc was tried", r.stdout)
        with open(page, encoding="utf-8") as f:
            html = f.read()
        self.assertGreater(html.count("data:image/jpeg;base64,"), 5)
        self.assertNotRegex(html, r'(src|href)="(?!data:|#)')
        self.assertIsNone(re.search(r"<script", html))
        # (nobody's folders in a page that may be handed on)
        self.assertNotIn(os.path.dirname(iso), html)

    def test_a_blu_rays_pictures_are_its_own(self):
        """Every menu whole, and each chapter's own picture: the start of the clip's first picture stood in front of
        every piece and was taken for it, smeared down to the foot (§570)."""
        def halves(name, *colours):
            each = "".join(f"color={c}:s=1280x360:r=24:d=2[{c}];" for c in colours)
            both = "".join(f"[{colours[k]}][{colours[k + 1]}]vstack[v{k}];" for k in range(0, len(colours), 2))
            self.ffmpeg("-f", "lavfi", "-i", each + both + "".join(f"[v{k}]" for k in range(0, len(colours), 2)) + f"concat=n={len(colours) // 2}",
                        *(["-frames:v", "1"] if name.endswith("png") else ["-c:v", "libx264", "-pix_fmt", "yuv420p"]), os.path.join(self.media, name))
        halves("halves.mp4", "red", "blue", "lime", "white")
        halves("halves.png", "white", "red")
        p, iso, _ = self.build({"version": 1, "disc": {"label": "HALVES", "format": "bluray", "standard": "NTSC", "aspect": "16:9"}, "titles": [{"id": "t1", "name": "One", "source": "halves.mp4", "chapters": ["0", "2"]}],
                                "menus": [{"id": "main", "background": "halves.png", "buttons": [{"id": "b1", "label": "PLAY", "x": 300, "y": 200, "action": "title:t1"}]}]}, name="halves")
        page = os.path.join(self.folder(), "report.html")
        self.cli("try", iso, "--project", p, "--save", page)
        with open(page, encoding="utf-8") as f:
            pictures = re.findall(r'data:image/jpeg;base64,([^"]+)', f.read())
        names = {(True, False, False): "red", (False, False, True): "blue", (False, True, False): "lime", (True, True, True): "white"}
        seen = []
        for x in pictures:
            r = subprocess.run(["ffmpeg", "-v", "error", "-f", "mjpeg", "-i", "-", "-vf", "scale=1:8:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], input=base64.b64decode(x), capture_output=True)
            seen.append([names.get(tuple(c > 128 for c in r.stdout[k:k + 3])) for k in (0, 21)])
        menu, first, second = ["white", "red"], ["red", "blue"], ["lime", "white"]
        # what starts first, the menu, the two chapters and the title's last picture
        self.assertEqual(seen, [menu, menu, first, second, second])

    def test_a_disc_with_a_fault_is_not_burned(self):
        data = check_kinds.project("plain")
        p, iso, _ = self.build(data)
        with open(iso, "r+b") as f:
            place = next(x for x in self.tried("files", iso)["files"] if x["path"].endswith("VTS_01_1.VOB"))["places"][0][0]
            f.seek(place + 2048 * 20)
            f.write(bytes(2048))
        self.assertEqual(self.cli("try", iso, ok=False).returncode, 5)
        r = self.events("burn", iso, ok=False)[-1]
        self.assertEqual((r["ok"], r["code"]), (False, "disc_faults"), r)
        self.assertEqual((r["count"], r["image"]), (1, iso))
        self.assertTrue(r["report"])
        self.assertIn("damaged", r["first"]["en"])

    def test_python_says_it_needs_2_0(self):
        import sys
        for args in (["try", "x.iso"], ["iso", "p", "-o", "x.iso", "--try"], ["burn", "x.iso", "--burn-anyway"]):
            r = subprocess.run([sys.executable, "-m", "oncemore", *args, "--json"], capture_output=True, text=True,
                               cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            self.assertIn("this needs oncemore 2.0", r.stdout + r.stderr, args)
            self.assertNotEqual(r.returncode, 0)

    def test_as_1_6_nothing_is_tried(self):
        p = self.project(check_kinds.project("plain"))
        iso = os.path.join(self.folder(), "o.iso")
        end = self.events("iso", p, "-o", iso, "--fast", ONCEMORE_AS_1_6="1")[-1]
        self.assertTrue(end["ok"])
        self.assertNotIn("tried", end)


@unittest.skipUnless(LIBBLURAY, "needs libbluray")
class AgainstLibbluray(Try):
    def test_keys(self):
        """The Blu-ray player on paper beside libbluray: the same playlists, sounds and subtitles after the same keys."""
        _, iso, _ = self.build(check_kinds.project("popup", True))
        for keys in ("enter", "down,enter", "enter,topmenu,up,enter,enter", "enter,live:popup,live:down,live:enter",
                     "enter,live:popup,live:down,live:down,live:enter", "down,down,down,enter", "down,down,enter"):
            with self.subTest(keys=keys), bluray_sim.Disc(LIBBLURAY, iso) as d:
                theirs = d.play(keys=keys.split(","), audio=True, max_bytes=60 * 2**20)
                ours = self.tried("play", iso, keys.replace("live:", ""))
                lists = [o["playlist"] for k, o in enumerate(ours) if k == 0 or o["playlist"] != ours[k - 1]["playlist"]]
                events = [v for n, v in theirs if n == "playlist"]
                self.assertEqual(events[:len(lists)], lists, theirs)
                # what is chosen once the last key was pressed, before the title ends
                last = max(k for k, e in enumerate(theirs) if e[0] == "key")
                rest = theirs[:last] + theirs[last:][:next((k for k, e in enumerate(theirs[last:]) if e[0] == "end"), None)]
                state = {n: v for n, v in rest if v not in (255, 4095)}
                # (a title with one sound: the chosen number stays with us, libbluray chooses the one there is)
                if 2 not in lists:
                    self.assertEqual(state["audio_stream"], ours[-1]["sound"], theirs)
                self.assertEqual(state["subtitles_shown"], int(ours[-1]["shown"]), theirs)
