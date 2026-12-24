"""A finished disc read back from its bytes (2.0, check; rust/src/tried/files.rs, dvdnav.rs, bdnav.rs), held against
readers that are not ours: libudfread and xorriso for the files, libdvdnav and libbluray for the navigation. The discs
are made here, by oncemore and by dvdauthor and genisoimage; damaged copies of them must give an error or an answer,
never a crash, and quickly.

`oncemore-core tried …` prints what the readers read as JSON (rust/src/tried/show.rs).
"""

import hashlib
import json
import os
import random
import shutil
import subprocess
import unittest

from . import bluray_sim, dvdnav_sim, udfread_sim
from .engine20 import Case

LIBUDFREAD, LIBDVDNAV, LIBBLURAY = udfread_sim.load_library(), dvdnav_sim.load_library(), bluray_sim.load_library()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tree(folder):
    """{path: SHA-256} of every file below a folder."""
    out = {}
    for top, _, names in os.walk(folder):
        for n in names:
            p = os.path.join(top, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, folder)] = sha(f.read())
    return out


class Read(Case):
    def tried(self, *args, ok=True):
        r = subprocess.run([self.engine, "tried", *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=300)
        self.assertEqual(r.returncode, 0 if ok else 1, f"tried {args}: {r.stdout[:500]}\n{r.stderr[-2000:]}")
        return json.loads(r.stdout)

    def run_tool(self, *args, **more):
        if shutil.which(args[0]) is None:
            self.skipTest(f"needs {args[0]}")
        r = subprocess.run([str(a) for a in args], stdin=subprocess.DEVNULL, capture_output=True, **more)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace")[-2000:])
        return r.stdout

    def files_of(self, path, *system):
        got = self.tried("files", path, *system)
        return got, {f["path"]: f["sha256"] for f in got["files"]}

    def damaged(self, path, rounds, seed=1, worst=5000, project=None):
        """Copies with bytes changed or cut off: each comes back with an answer or an error. With `project`, the
        whole of what is said of a disc too, by itself and held against its project (§550)."""
        got = self.tried("damage", path, seed, rounds, *([project] if project else []))
        self.assertGreater(got["bad"], 0, "nothing was hurt")
        self.assertGreater(got["good"], 0)
        self.assertLess(got["slowest_ms"], worst)


class FilesOfADisc(Read):
    """Images with folders in folders, long names, names in Japanese and an empty file."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import tempfile
        cls.d = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-2-check-"))
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.src = os.path.join(cls.d, "src")
        for rel, data in {
            "BDMV/index.bdmv": b"INDX0200" + bytes(200), "BDMV/MovieObject.bdmv": b"MOBJ0200",
            "BDMV/STREAM/00001.m2ts": os.urandom(192 * 3200), "BDMV/PLAYLIST/00001.mpls": b"MPLS",
            "BDMV/AUXDATA/empty.bin": b"", "Extras/deep/deeper/日本語の名前.txt": "中身".encode(),
            "Extras/A rather long name, with a comma.jpeg": os.urandom(5000), "VIDEO_TS/VIDEO_TS.IFO": b"DVDVIDEO-VMG" + bytes(2036),
            "VIDEO_TS/VTS_01_1.VOB": os.urandom(2048 * 40),
        }.items():
            p = os.path.join(cls.src, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)
        # so many files that their folder's list is longer than a sector
        os.makedirs(os.path.join(cls.src, "Many"))
        for k in range(300):
            with open(os.path.join(cls.src, "Many", f"file number {k:03}.txt"), "wb") as f:
                f.write(b"%d" % k)

    def made(self, *more):
        iso = os.path.join(self.folder(), "x.iso")
        # (Homebrew has it under the name it had first, with no limit to allow)
        tool = "genisoimage" if shutil.which("genisoimage") else "mkisofs"
        self.run_tool(tool, "-quiet", "-V", "VOLUME", *[x for x in more if tool != "mkisofs" or x != "-allow-limited-size"], "-o", iso, self.src)
        return iso

    def written(self):
        """What such an image holds: genisoimage writes the names as they are; mkisofs on a Mac writes each byte
        of one as a character, whatever coding it is told (each was tried), and so it has to be read."""
        return {p if shutil.which("genisoimage") else p.encode().decode("latin-1"): h for p, h in tree(self.src).items()}

    def same_as_libudfread(self, iso, got):
        if LIBUDFREAD is None:
            self.skipTest("needs libudfread")
        with udfread_sim.Image(LIBUDFREAD, iso) as image:
            self.assertEqual(got["label"], image.volume_id())
            for f in got["files"]:
                data = image.read("/" + f["path"])
                self.assertEqual((f["size"], f["sha256"]), (len(data), sha(data)), f["path"])

    def test_udf_102(self):
        iso = self.made("-udf", "-J", "-joliet-long", "-allow-limited-size")
        got, files = self.files_of(iso)
        self.assertEqual((got["system"], got["revision"], got["notes"]), ("Udf", 0x102, []))
        self.assertEqual(files, self.written())
        self.same_as_libudfread(iso, got)
        self.assertEqual(got["discs"], [["Dvd", "VIDEO_TS"], ["Bluray", "BDMV"]])
        # the same places by the other file system of the image
        other, same = self.files_of(iso, "iso")
        self.assertEqual(same, files)
        self.assertEqual([f["places"] for f in other["files"] if f["size"]], [f["places"] for f in got["files"] if f["size"]])

    def test_udf_250(self):
        from oncemore._vendor.udfkit import bluray
        iso = os.path.join(self.folder(), "x.iso")
        bluray.write_image(self.src, iso, "BD_VOLUME")
        got, files = self.files_of(iso)
        self.assertEqual((got["system"], got["revision"], got["notes"]), ("Udf", 0x250, []))
        self.assertEqual(files, tree(self.src))
        self.same_as_libudfread(iso, got)
        self.tried("files", iso, "iso", ok=False)
        self.spare_copies(iso, files)

    def spare_copies(self, iso, files):
        """The first anchor, the first volume description and the metadata file are read from their copies when broken."""
        with open(iso, "rb") as f:
            whole = f.read()
        start = int.from_bytes(whole[34 * 2048 + 188:34 * 2048 + 192], "little")
        for sector, note in ((256, "anchor"), (35, "volume descriptor"), (start, "metadata")):
            with open(iso, "wb") as f:
                f.write(whole)
                f.seek(sector * 2048 + 20)
                f.write(b"\xa5\x5a")
            got, same = self.files_of(iso)
            self.assertEqual(same, files, note)
            self.assertIn(note, " ".join(got["notes"]))

    def test_iso_9660(self):
        got, files = self.files_of(self.made("-J", "-joliet-long"))
        self.assertEqual((got["system"], got["label"]), ("Iso9660", "VOLUME"))
        self.assertEqual(files, self.written())
        # without the long names: those of ISO 9660, the same bytes
        iso = self.made("-iso-level", "2")
        got, files = self.files_of(iso)
        self.assertEqual(sorted(files.values()), sorted(tree(self.src).values()))
        out = os.path.join(self.folder(), "out")
        self.run_tool("xorriso", "-osirrox", "on", "-indev", iso, "-extract", "/VIDEO_TS", out)
        self.assertEqual({p: h for p, h in files.items() if p.startswith("VIDEO_TS/")},
                         {"VIDEO_TS/" + p: h for p, h in tree(out).items()})

    def test_a_folder(self):
        got, files = self.files_of(self.src)
        self.assertEqual((got["system"], got["label"]), ("Folder", "src"))
        self.assertEqual(files, tree(self.src))
        # the folder of the films itself: that folder of a disc, and nothing beside it
        got, files = self.files_of(os.path.join(self.src, "VIDEO_TS"))
        self.assertEqual(got["discs"], [["Dvd", "VIDEO_TS"]])
        self.assertEqual(sorted(files), ["VIDEO_TS/VIDEO_TS.IFO", "VIDEO_TS/VTS_01_1.VOB"])
        # a camera's card
        card = self.folder()
        os.makedirs(os.path.join(card, "PRIVATE", "AVCHD", "BDMV"))
        with open(os.path.join(card, "PRIVATE", "AVCHD", "BDMV", "INDEX.BDM"), "wb") as f:
            f.write(b"INDX0100")
        self.assertEqual(self.files_of(card)[0]["discs"], [["Avchd", "PRIVATE/AVCHD/BDMV"]])

    def test_not_a_disc(self):
        d = self.folder()
        with open(os.path.join(d, "x.iso"), "wb") as f:
            f.write(os.urandom(300 * 2048))
        self.assertEqual(self.tried("files", os.path.join(d, "x.iso"), ok=False)["error"], "disc_no_file_system")
        self.assertEqual(self.tried("files", os.path.join(d, "none.iso"), ok=False)["error"], "disc_not_found")
        open(os.path.join(d, "empty.iso"), "wb").close()
        self.assertEqual(self.tried("files", os.path.join(d, "empty.iso"), ok=False)["error"], "disc_no_file_system")
        self.assertEqual(self.tried("dvd", d, ok=False)["error"], "disc_no_file")
        self.assertEqual(self.tried("bluray", d, ok=False)["error"], "disc_no_file")

    def test_an_image_cut_short(self):
        iso = self.made("-udf")
        with open(iso, "r+b") as f:
            f.truncate(os.path.getsize(iso) - 700 * 2048)
        got = self.tried("files", iso, ok=False)
        self.assertEqual(got["error"], "disc_damaged")
        self.assertIn("the image ends before", got["message"])

    def test_copy_protection(self):
        """Files in a folder of keys, or scrambled streams; an empty folder of keys protects nothing."""
        d = self.folder()

        def put(rel, data=None):
            p = os.path.join(d, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if data is not None:
                with open(p, "wb") as f:
                    f.write(data)

        def says(path=None):
            return self.tried("files", path or d)["protected"]

        packet = bytes([0, 0, 0, 0, 0x47, 0x10, 0x11, 0x10]) + bytes(184)
        clear = packet * 32 * 400
        put("BDMV/index.bdmv", b"INDX0200")
        put("BDMV/STREAM/00001.m2ts", clear)
        put("AACS/")
        self.assertFalse(says())
        put("AACS/DUPLICATE/Unit_Key_RO.inf", b"x")
        self.assertTrue(says())
        self.assertTrue(says(os.path.join(d, "BDMV")))
        shutil.rmtree(os.path.join(d, "AACS"))
        # one unit in four hundred, where the packets do not begin as they do
        for first in (0, 63, 200):
            put("BDMV/STREAM/00001.m2ts", clear[:first * 6144] + packet[:16] + os.urandom(6128) + clear[(first + 1) * 6144:])
            self.assertTrue(says(), first)
        put("BDMV/STREAM/00001.m2ts", clear[:7] + b"\x90" + clear[8:])
        self.assertTrue(says())
        put("BDMV/STREAM/00001.m2ts", bytes(6144) + clear[6144:])
        self.assertFalse(says())
        # a DVD: a pack that says so
        d = self.folder()
        pack = b"\0\0\1\xba" + bytes(10) + b"\0\0\1\xe0\x07\xec\x81" + bytes(2027)
        put("VIDEO_TS/VIDEO_TS.IFO", b"DVDVIDEO-VMG")
        put("VIDEO_TS/VTS_01_1.VOB", pack * 600)
        self.assertFalse(says())
        put("VIDEO_TS/VTS_01_1.VOB", pack * 310 + pack[:20] + b"\xb1" + pack[21:] + pack * 289)
        self.assertTrue(says())

    def test_damaged_images(self):
        from oncemore._vendor.udfkit import bluray
        self.damaged(self.made("-udf"), 150)
        iso = os.path.join(self.folder(), "x.iso")
        bluray.write_image(self.src, iso, "BD_VOLUME")
        self.damaged(iso, 150)


PROJECT = {
    "version": 1, "disc": {"label": "READ_ME", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:main"},
    "titles": [
        {"id": "t1", "name": "One", "source": "a.mp4", "chapters": [0, 2, 4], "end_action": "menu:main", "remote_menu": "main",
         "audio_tracks": [{"lang": "ja"}, {"source": "b.wav", "lang": "en"}],
         "subtitles": [{"file": "a.srt", "lang": "en"}, {"file": "j.srt", "lang": "ja"}]},
        {"id": "t2", "name": "Two", "source": "b.mp4", "chapters": [0, 2], "end_action": "title:t3", "remote_menu": "more",
         "buttons": [{"id": "x", "start": 0.0, "end": 1.0, "x": 100, "y": 100, "width": 80, "height": 60, "action": "title:t3"},
                     {"id": "y", "start": 0.0, "end": 1.0, "x": 300, "y": 100, "width": 80, "height": 60, "action": "chapter:t1:2"}]},
        {"id": "t3", "name": "Three", "source": "a.mp4", "angles": ["a2.mp4"], "chapters": [0, 3], "end_action": "lastmenu"}],
    "menus": [
        {"id": "main", "background_color": "#203040", "buttons": [
            {"id": "p", "label": "Play", "x": 100, "y": 100, "action": "title:t1"},
            {"id": "q", "label": "Chapter", "x": 100, "y": 200, "action": "chapter:t1:2", "audio": 2, "subtitle": 1},
            {"id": "m", "label": "More", "x": 400, "y": 100, "action": "menu:more"},
            {"id": "all", "label": "All", "x": 400, "y": 200, "action": "playall"},
            {"id": "w", "label": "Once", "x": 400, "y": 300, "action": "menu:once"}]},
        {"id": "once", "background_color": "#304020", "duration": 2, "loop": 1, "end_action": "title:t2", "return_to": "more",
         "buttons": [{"id": "b2", "label": "Back", "x": 100, "y": 100, "action": "menu:main"}]},
        {"id": "more", "background_color": "#403020", "buttons": [
            {"id": "b", "label": "Back", "x": 100, "y": 100, "action": "menu:main"},
            {"id": "two", "label": "Two", "x": 100, "y": 200, "action": "title:t2"}]}]}


class Built(Read):
    """A disc of PROJECT, built once for the class."""
    FORMAT = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import tempfile
        cls.d = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-2-check-"))
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        me = cls("setUp")
        # (setUpClass has no test of its own to run the helpers with)
        for name, picture, tone, seconds in (("a", "testsrc2", 440, 6), ("b", "smptebars", 880, 4), ("a2", "testsrc", 440, 6)):
            me.video(os.path.join(cls.d, name + ".mp4"), seconds, "640x360", "30000/1001", picture, f"sine=frequency={tone}",
                     video=("-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"))
        me.ffmpeg("-f", "lavfi", "-i", "sine=frequency=330:duration=6", os.path.join(cls.d, "b.wav"))
        for name, at, words in (("a", 1, "Hello"), ("j", 2, "Konnichiwa")):
            with open(os.path.join(cls.d, name + ".srt"), "w", encoding="utf-8") as f:
                f.write(f"1\n00:00:0{at},000 --> 00:00:0{at + 2},000\n{words}\n")
        # (buttons in a title's picture are a DVD's)
        titles = [{k: v for k, v in t.items() if k != "buttons" or cls.FORMAT == "dvd"} for t in PROJECT["titles"]]
        cls.write(cls.d, dict(PROJECT, titles=titles))
        cls.iso = os.path.join(cls.d, "disc.iso")
        home = os.path.join(cls.d, "home")
        env = dict(os.environ, HOME=home, ONCEMORE_CONFIG=home + "/config", ONCEMORE_CACHE=home + "/cache")
        os.makedirs(home)
        r = subprocess.run([cls.engine, "cli", "iso", cls.d, "-o", cls.iso, "--format", cls.FORMAT, "--fast"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env, timeout=900)
        if r.returncode:
            raise AssertionError(r.stdout + r.stderr)


class ADvd(Built):
    FORMAT = "dvd"

    def test_against_libdvdnav(self):
        if LIBDVDNAV is None:
            self.skipTest("needs libdvdnav")
        got = self.tried("dvd", self.iso)
        self.assertEqual(got["notes"], [])
        against_libdvdnav(self, self.iso, got)

    def test_keys_against_libdvdnav(self):
        if LIBDVDNAV is None:
            self.skipTest("needs libdvdnav")
        pressed = keys_against_libdvdnav(self, self.iso, 12)
        self.assertEqual(set(pressed), set(KEYS))

    def test_a_menu_ends_and_a_title_has_buttons(self):
        """The menu that plays once ends in t2, which has buttons in its picture. (On the disc it is title 3: a title
        with buttons has a program chain of its own shape and comes after the others.)"""
        if LIBDVDNAV is None:
            self.skipTest("needs libdvdnav")
        ours = self.tried("play", self.iso, "right,down,down,enter,end,right,enter")
        with dvdnav_sim.DvdSim(self.iso, LIBDVDNAV) as d:
            d.wait_menu()
            d.activate(5)
            menu = where(d)
            self.assertEqual((ours[4]["place"][1], ours[4]["lit"]), menu[1:])
            self.assertEqual((ours[5]["kind"], tuple(ours[5]["place"])), ("title", d.wait_title()))
            self.assertEqual(ours[5]["place"], [3, 1])
            d.run_until(lambda e: e == dvdnav_sim.EV_NAV_PACKET and d.button_count())
            self.assertEqual([ours[5]["lit"], ours[6]["lit"]], [d.highlight(), d.move("right")])
            d.activate()
            self.assertEqual((*ours[7]["place"],), where(d)[1:])
            self.assertEqual(ours[7]["place"], [1, 2])

    def test_angles_and_streams(self):
        if LIBDVDNAV is None:
            self.skipTest("needs libdvdnav")
        # the second button: chapter 2 with the second sound and the first subtitles
        ours = self.tried("play", self.iso, "down,enter")[-1]
        with dvdnav_sim.DvdSim(self.iso, LIBDVDNAV) as d:
            d.wait_menu()
            d.activate(2)
            self.assertEqual((*ours["place"],), d.wait_title())
            self.assertEqual((ours["sound"], ours["subtitle"]), (d.active_audio(), 0))
            self.assertTrue(d.active_subtitle()[1])
        # more: t2, on to t3 with its two angles (title 2 of the disc)
        ours = self.tried("play", self.iso, "right,enter,down,enter,end,angle,next,angle")
        self.assertEqual([(o["place"], o["angle"]) for o in ours[5:]], [([2, 1], 1), ([2, 1], 2), ([2, 2], 2), ([2, 2], 1)])
        with dvdnav_sim.DvdSim(self.iso, LIBDVDNAV) as d:
            d.wait_menu()
            d.activate(3)
            where(d)
            d.activate(2)
            d.run_until(lambda e: e == dvdnav_sim.EV_NAV_PACKET and d.title_part() == (2, 1))
            self.assertEqual(d.angle(), (1, 2))
            self.assertTrue(d.change_angle(2))
            self.assertTrue(d.next_chapter())
            self.assertEqual((where(d), d.angle()), (("title", 2, 2), (2, 2)))

    def test_what_the_project_asks_for(self):
        got = self.tried("dvd", self.iso)
        self.assertEqual([(t["chapters"], t["angles"]) for t in got["titles"]], [(3, 1), (2, 2), (2, 1)])
        one = got["sets"][got["titles"][0]["set"] - 1]
        self.assertEqual([a["lang"] for a in one["streams"]["audio"]], ["ja", "en"])
        self.assertEqual([a["lang"] for a in one["streams"]["subtitles"]], ["en", "ja"])
        self.assertTrue(one["streams"]["wide"])
        first = one["chains"][one["chapters"][0][0][0] - 1]["chain"]
        self.assertAlmostEqual(sum(c["seconds"] for c in first["cells"]), 6, delta=0.1)
        # every command of a disc of ours is known
        self.assertNotIn('"None"', json.dumps(got))

    def test_the_spare_copy(self):
        disc = os.path.join(self.folder(), "disc")
        self.run_tool("xorriso", "-osirrox", "on", "-indev", self.iso, "-extract", "/", disc)
        self.run_tool("chmod", "-R", "u+w", disc)
        ifo = os.path.join(disc, "VIDEO_TS", "VTS_01_0.IFO")
        want = self.tried("dvd", disc)
        with open(ifo, "r+b") as f:
            f.truncate(3000)
        got = self.tried("dvd", disc)
        self.assertIn("VTS_01_0.BUP", got["notes"][0])
        self.assertEqual(got["sets"], want["sets"])
        os.remove(ifo.replace(".IFO", ".BUP"))
        self.assertEqual(self.tried("dvd", disc, ok=False)["error"], "disc_damaged")
        self.damaged(self.iso, 100)

    def test_damaged_navigation(self):
        disc = os.path.join(self.folder(), "disc")
        self.run_tool("xorriso", "-osirrox", "on", "-indev", self.iso, "-extract", "/", disc)
        self.damaged(disc, 400)
        self.damaged(disc, 60, seed=2, project=self.d)


def against_libdvdnav(test, path, got):
    """Titles, chapters, angles, languages, and every menu reached from the start with its buttons and arrow keys."""
    with dvdnav_sim.DvdSim(path, LIBDVDNAV) as d:
        test.assertEqual(len(got["titles"]), d.num_titles())
        for k, t in enumerate(got["titles"], 1):
            test.assertEqual((t["chapters"], t["angles"]), (d.num_parts(k), d.num_angles(k)), f"title {k}")
    seen = set()
    with dvdnav_sim.DvdSim(path, LIBDVDNAV) as d:
        d.wait_menu()
        menus_seen(test, d, got, seen)
        first = d.pgcn()
        count = d.button_count()
    # each button of the first menu pressed on a disc begun again: what comes, a menu or a title with its streams
    for b in range(1, count + 1):
        with dvdnav_sim.DvdSim(path, LIBDVDNAV) as d:
            d.wait_menu()
            test.assertEqual(d.pgcn(), first)
            d.activate(b)
            d.run_until(lambda e: e == dvdnav_sim.EV_NAV_PACKET and (d.domain() == "title" or d.pgcn() != first and d.button_count()))
            if d.domain() != "title":
                menus_seen(test, d, got, seen)
                continue
            title = d.title_part()[0]
            t = got["titles"][title - 1]
            s = got["sets"][t["set"] - 1]
            for k, a in enumerate(s["streams"]["audio"]):
                test.assertEqual(a["lang"] or None, d.audio_lang(k))
                test.assertEqual(a["channels"], d.audio_channels(k))
            for k, a in enumerate(s["streams"]["subtitles"]):
                test.assertEqual(a["lang"] or None, d.subtitle_lang(k))
    test.assertGreater(len(seen), 1)


KEYS = ["up", "down", "left", "right", "enter", "enter", "enter", "menu", "title", "next", "prev", "return", "end"]


def keys_against_libdvdnav(test, path, seeds, keys=KEYS, count=30):
    """The same keys pressed on libdvdnav and on ours: place, chapter and lit button after each."""
    pressed = {}
    for seed in range(seeds):
        r = random.Random(seed)
        names = [r.choice(keys) for _ in range(count)]
        ours = test.tried("play", path, ",".join(names))
        with dvdnav_sim.DvdSim(path, LIBDVDNAV) as d:
            for k, o in enumerate(ours):
                went = True
                if k:
                    went = press(d, names[k - 1])
                    pressed[names[k - 1]] = pressed.get(names[k - 1], 0) + 1
                now = where(d, went)
                place = o.get("place")
                want = {"title": lambda: ("title", *place), "stopped": lambda: ("stopped",),
                        "menu": lambda: ("menu", place[1], o["lit"]) if place[0] else ("vmgm", o["lit"])}[o["kind"]]() \
                    if "kind" in o else o
                test.assertEqual(want, now, f"seed {seed}: {names[:k]}")
                if now == ("stopped",):
                    break
    return pressed


def where(d, on=True):
    """Where libdvdnav comes to rest; `on`: from here to the next navigation pack (every pack is some time passing)."""
    for _ in range(200_000):
        e = d.step() if on else dvdnav_sim.EV_NAV_PACKET
        if d.stopped:
            return ("stopped",)
        if e == dvdnav_sim.EV_NAV_PACKET:
            if d.domain() == "title":
                return ("title", *d.title_part())
            if d.button_count():
                return ("vmgm", d.highlight()) if d.domain() == "vmgm" else ("menu", d.pgcn(), d.highlight())
        on = True
    raise AssertionError("libdvdnav goes on without end")


def press(d, key):
    """Whether the key went somewhere."""
    menu = d.domain() != "title"
    if not menu and key in ("up", "down", "left", "right", "enter"):
        # (buttons in the picture of a title)
        menu = d.button_count() > 0
    if key == "enter" and menu:
        d.activate()
        return True
    if key in ("menu", "title"):
        return d.lib.dvdnav_menu_call(d.h, 3 if key == "menu" else 2) == dvdnav_sim.DVDNAV_STATUS_OK
    if key == "next":
        return d.next_chapter()
    if key == "prev":
        return d.prev_chapter()
    if key == "return":
        return d.go_up()
    if key == "end" and not menu:
        # on until a cell comes that is not the next of this title
        n, last = len(d.cells), d.cells[-1]
        while not d.stopped:
            d.step()
            if len(d.cells) > n:
                n, new = len(d.cells), d.cells[-1]
                if new[:2] != last[:2] or new[2] <= last[2]:
                    break
                last = new
        return True
    if key == "end":
        # a menu plays on, unless its picture is held until a key
        n, stills = len(d.cells), len(d.stills)
        d.skip_stills = False
        while not d.stopped and len(d.cells) == n and d.domain() != "title":
            d.step()
            if len(d.stills) > stills:
                if d.stills[-1][3] == 255:
                    break
                d.lib.dvdnav_still_skip(d.h)
        d.skip_stills = True
        return len(d.cells) > n or d.domain() == "title"
    if menu:
        d.move(key)
    return False


def menus_seen(test, d, got, seen):
    """The menu libdvdnav is in: its buttons' places and where the arrows lead, as our reader has them."""
    domain, number = d.domain(), d.pgcn()
    if (domain, number) in seen:
        return
    seen.add((domain, number))
    if domain == "vmgm":
        # (libdvdnav gives no number for a manager's menu: these discs have one)
        ours, = (c["buttons"]["list"] for c in got["menus"][0]["chains"] if c["buttons"])
    else:
        ours = got["sets"][0]["menus"][0]["chains"][number - 1]["buttons"]["list"]
    test.assertEqual(len(ours), d.button_count())
    for k, b in enumerate(ours, 1):
        test.assertEqual(tuple(b["area"]), d.highlight_area(k), f"{domain} {number}, button {k}")
        for way, to in zip(("up", "down", "left", "right"), b["to"]):
            d.select(k)
            test.assertEqual(d.move(way), to or k, f"{domain} {number}, button {k} {way}")


class DvdauthorsDvd(Read):
    """A disc of another program: a manager's menu, two title sets with menus of their own (one below the other), PAL, two
    languages, registers, conditions, calls that come back, chains one after the other."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import tempfile
        for name in ("dvdauthor", "spumux"):
            if shutil.which(name) is None:
                raise unittest.SkipTest(f"needs {name}")
        cls.d = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-2-check-"))
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.out = make_dvdauthor(cls("setUp"), cls.d)

    def test_two_title_sets(self):
        if LIBDVDNAV is None:
            self.skipTest("needs libdvdnav")
        got = self.tried("dvd", self.out)
        against_libdvdnav(self, self.out, got)
        self.assertEqual([t["set"] for t in got["titles"]], [1, 1, 2])
        for s, seconds in zip(got["sets"], (4, 3)):
            self.assertTrue(s["streams"]["pal"])
            self.assertFalse(s["streams"]["wide"])
            self.assertEqual([a["lang"] for a in s["streams"]["audio"]], ["de", "fr"])
            self.assertAlmostEqual(s["chains"][0]["chain"]["seconds"], seconds, delta=0.2)
            self.assertEqual(s["menus"][0]["lang"], "en")
            # the set's own number of sectors is that of its files
            n = got["sets"].index(s) + 1
            size = sum(os.path.getsize(os.path.join(self.out, "VIDEO_TS", f))
                       for f in os.listdir(os.path.join(self.out, "VIDEO_TS")) if f.startswith(f"VTS_{n:02}"))
            self.assertEqual((s["last_sector"] + 1) * 2048, size)
            self.assertLess(s["vobus"][-1], s["sectors"])
        self.damaged(self.out, 300)

    def test_keys_against_libdvdnav(self):
        if LIBDVDNAV is None:
            self.skipTest("needs libdvdnav")
        pressed = keys_against_libdvdnav(self, self.out, 25)
        self.assertEqual(set(pressed), set(KEYS))
        # a chapter jumped to begins with the title's first commands: title 1 counts, and at 9 title 2 leaves for it
        for times, place in ((1, [2, 1]), (2, [1, 1])):
            ours = self.tried("play", self.out, "1,menu," + "3,2,menu," * times + "2")
            self.assertEqual(ours[-1]["place"], place)
        # the same with a second menu that Return leaves for the first (dvdauthor cannot say so: written into the table)
        disc = os.path.join(self.folder(), "disc")
        shutil.copytree(self.out, disc)
        ifo = os.path.join(disc, "VIDEO_TS", "VTS_01_0.IFO")
        with open(ifo, "r+b") as f:
            d = f.read()
            table = int.from_bytes(d[0xD0:0xD4], "big") * 2048
            language = table + int.from_bytes(d[table + 12:table + 16], "big")
            second = language + int.from_bytes(d[language + 8 + 8 + 4:language + 8 + 8 + 8], "big")
            self.assertEqual(d[second + 0xA0:second + 0xA2], b"\0\0")
            f.seek(second + 0xA0)
            f.write(b"\0\1")
        ours = self.tried("play", disc, "4,3,return")
        self.assertEqual([o["place"] for o in ours[-2:]], [[1, 2], [1, 1]])
        keys_against_libdvdnav(self, disc, 20, KEYS + ["return"] * 5 + ["down"] * 3)


def make_dvdauthor(test, d):
    """The disc's folder. (dvdauthor's own words for the commands: its manual page)"""
    env = dict(os.environ, VIDEO_FORMAT="PAL")
    for name, colour, seconds in (("one", "red", 4), ("two", "blue", 3), ("plain", "gray", 1)):
        test.ffmpeg("-f", "lavfi", "-i", f"color={colour}:s=720x576:r=25:d={seconds}", "-f", "lavfi", "-i", f"sine=d={seconds}",
                    "-f", "lavfi", "-i", f"sine=500:d={seconds}", "-map", "0", "-map", "1", "-map", "2", "-target", "pal-dvd",
                    "-g", "12", "-b:v", "2000k", "-maxrate", "4000k", "-bufsize", "1835k", os.path.join(d, name + ".mpg"))
    test.ffmpeg("-f", "lavfi", "-i", "color=black@0:s=720x576,format=rgba,drawbox=100:100:200:50:white:fill:replace=1,"
                "drawbox=100:200:200:50:white:fill:replace=1,drawbox=100:300:200:50:white:fill:replace=1,"
                "drawbox=100:400:200:50:white:fill:replace=1", "-frames:v", "1", os.path.join(d, "hi.png"))
    ring = "".join(f'<button name="{n}" x0="100" y0="{y}" x1="300" y1="{y + 50}" up="{u}" down="{w}"/>'
                   for n, y, u, w in (("a", 100, "d", "b"), ("b", 200, "a", "c"), ("c", 300, "b", "d"), ("d", 400, "c", "a")))
    with open(os.path.join(d, "spu.xml"), "w") as f:
        f.write(f'<subpictures><stream><spu start="0" force="yes" highlight="hi.png">{ring}</spu></stream></subpictures>')
    with open(os.path.join(d, "plain.mpg"), "rb") as i, open(os.path.join(d, "menu.mpg"), "wb") as o:
        r = subprocess.run(["spumux", "spu.xml"], stdin=i, stdout=o, stderr=subprocess.PIPE, cwd=d, env=env)
    test.assertEqual(r.returncode, 0, r.stderr)

    def menu(attributes, buttons, before="", after=""):
        return (f"<pgc {attributes}><pre>{before}</pre><vob file=\"menu.mpg\" pause=\"inf\"/>"
                + "".join(f'<button name="{n}">{c}</button>' for n, c in zip("abcd", buttons)) + f"<post>{after}</post></pgc>")

    def title(film, chapters, before, after):
        return f'<pgc><pre>{before}</pre><vob file="{film}.mpg" chapters="{chapters}"/><post>{after}</post></pgc>'

    look = '<video format="pal" aspect="4:3"/><audio lang="en"/>'
    films = '<video format="pal" aspect="4:3"/><audio lang="de"/><audio lang="fr"/>'
    with open(os.path.join(d, "dvd.xml"), "w") as f:
        f.write(
            "<dvdauthor><vmgm><menus>" + look
            + menu("", ["jump title 1;", "jump titleset 2 menu;", "jump title 3;", "g3 = g3 + 1; jump titleset 1 menu;"])
            + "</menus></vmgm><titleset><menus>" + look
            + menu('entry="root"', ["g1 = 0; jump title 1;", "g1 = 1; jump title 2;", "jump menu 2;", "jump vmgm menu;"],
                   before="if (g3 gt 1) { g3 = 0; button = 2048; }")
            + menu('', ["resume;", "audio = 1; jump title 1 chapter 3;", "g2 = g2 ^ 5; jump menu 2;",
                              "if (g2 eq 0) jump title 2; jump menu 1;"])
            + "</menus><titles>" + films
            + title("one", "0,1,2", "g4 = g4 + 3;", "if (g1 == 1) jump title 2; call vmgm menu;")
            + title("two", "0,2", "if (g4 ge 9) { g4 = 0; jump title 1; }", "g1 = 0; call menu entry root;")
            + "</titles></titleset><titleset><menus>" + look
            + menu('entry="root"', ["jump title 1;", "g5 = 7; g5 = g5 - 3; if (g5 == 4) jump title 1 chapter 2;", "jump vmgm menu;",
                                    "g6 = random(1); if (g6 le 1) jump menu 1;"])
            + "</menus><titles>" + films + title("two", "0,2", "g8 = g8 + 1;", "if (g7 lt 2) { g7 = g7 + 1; jump chapter 2; } g7 = 0; "
                    "if (g8 ge 3) { g8 = 0; call vmgm menu; } call menu entry root;") + "</titles></titleset></dvdauthor>")
    test.run_tool("dvdauthor", "-o", "out", "-x", "dvd.xml", cwd=d, env=env)
    return os.path.join(d, "out")


class ABluray(Built):
    FORMAT = "bluray"

    def test_against_libbluray(self):
        if LIBBLURAY is None:
            self.skipTest("needs libbluray")
        got = self.tried("bluray", self.iso)
        self.assertEqual(got["notes"], [])
        with bluray_sim.Disc(LIBBLURAY, self.iso) as d:
            self.assertEqual(len(got["titles"]), d.info()["titles"])
            self.assertGreater(len(got["playlists"]), 3)
            for name, p in got["playlists"].items():
                want = d.playlist(int(name))
                self.assertAlmostEqual(p["duration"] / 45000, want["duration"], places=3, msg=name)
                self.assertEqual(len(p["chapters"]), len(want["chapters"]), name)
                for a, b in zip(p["chapters"], want["chapters"]):
                    self.assertAlmostEqual(a / 45000, b, places=3)
                self.assertEqual(max(len(i["angles"]) for i in p["items"]), d.angles(int(name)))
                self.assertEqual(p["items"][0]["angles"][0], want["clip"])
                of = {k: [s for s in p["items"][0]["streams"] if s["kind"] == k] for k in ("Video", "Audio", "Subtitle")}
                self.assertEqual([(s["coding"], s["format"], s["rate"]) for s in of["Video"]], want["video"])
                self.assertEqual([(s["coding"], s["format"], s["lang"]) for s in of["Audio"]], want["audio"])
                self.assertEqual([(s["coding"], s["lang"]) for s in of["Subtitle"]], want["pg"])

    def test_the_menu_is_where_libbluray_draws_it(self):
        if LIBBLURAY is None:
            self.skipTest("needs libbluray")
        got = self.tried("bluray", self.iso)
        with bluray_sim.Disc(LIBBLURAY, self.iso) as d:
            events = d.play(keys=["down", "up"], max_bytes=30 * 2**20)
        drawn = next(v for k, v in events if k == "menu" and v)
        lit = [(x, y, w, h) for _, x, y, w, h, colour in drawn if colour]
        menus = [m for m in got["menus"].values() if not m["popup"]]
        buttons = [b for m in menus for p in m["pages"] for g in p["groups"] for b in g["buttons"]]
        self.assertTrue(lit)
        self.assertIn(lit[0], [(*b["at"], *b["size"]) for b in buttons])

    def test_commands(self):
        """Every command of a disc of ours is known, and a pressed button starts the title its command names."""
        got = self.tried("bluray", self.iso)
        self.assertNotIn('"means": "None"', json.dumps(got))
        if LIBBLURAY is None:
            self.skipTest("needs libbluray")
        menu = next(m for m in got["menus"].values() if not m["popup"])
        buttons = [b for g in menu["pages"][0]["groups"] for b in g["buttons"]]
        first = [b["commands"][-1]["means"] for b in buttons][0]
        with bluray_sim.Disc(LIBBLURAY, self.iso) as d:
            events = d.play(keys=["enter"], max_bytes=30 * 2**20)
        after = events[events.index(("key", "enter")) + 1:]
        self.assertEqual(first, f"Some(JumpTitle(Number({next(v for k, v in after if k == 'title')})))")

    def test_clips(self):
        """The packets and entry points are those of the streams: each point a packet where the picture begins anew."""
        got = self.tried("bluray", self.iso)
        files = {f["path"]: f for f in self.tried("files", self.iso)["files"]}
        self.assertGreater(len(got["clips"]), 4)
        with open(self.iso, "rb") as iso:
            for name, c in got["clips"].items():
                f = files[f"BDMV/STREAM/{name}.m2ts"]
                self.assertEqual(c["packets"] * 192, f["size"], name)
                video = c["maps"][0]
                self.assertEqual(video["pid"], c["streams"][0][0]["pid"])
                (start, size), = f["places"]
                for pts, packet in video["points"]:
                    iso.seek(start + packet * 192)
                    p = iso.read(192)
                    self.assertEqual((p[4], (p[5] & 31) << 8 | p[6], p[5] & 0x40), (0x47, video["pid"], 0x40))
                    pes = p[8 + (1 + p[8] if p[7] & 0x20 else 0):]
                    self.assertEqual(pes[:4], b"\0\0\1\xe0")
                    t = (pes[9] >> 1 & 7) << 30 | pes[10] << 22 | pes[11] >> 1 << 15 | pes[12] << 7 | pes[13] >> 1
                    self.assertEqual(pts, t >> 9 << 9)

    def test_damaged_navigation(self):
        disc = os.path.join(self.folder(), "disc")
        for f in self.tried("files", self.iso)["files"]:
            if f["path"].startswith("BDMV/") and f["size"]:
                p = os.path.join(disc, f["path"])
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(self.iso, "rb") as i, open(p, "wb") as o:
                    for at, n in f["places"]:
                        i.seek(at)
                        o.write(i.read(n))
        self.assertEqual(self.tried("bluray", disc)["playlists"], self.tried("bluray", self.iso)["playlists"])
        self.damaged(disc, 300)
        self.damaged(disc, 40, seed=2, project=self.d)
        # the same as a camera writes it on its card: names of eight and three letters
        card = os.path.join(self.folder(), "PRIVATE", "AVCHD", "BDMV")
        for top, _, names in os.walk(os.path.join(disc, "BDMV")):
            for n in names:
                rel = os.path.relpath(os.path.join(top, n), os.path.join(disc, "BDMV")).upper()
                for a, b in (("MOVIEOBJECT", "MOVIEOBJ"), (".BDMV", ".BDM"), (".MPLS", ".MPL"), (".CLPI", ".CPI"), (".M2TS", ".MTS")):
                    rel = rel.replace(a, b)
                os.makedirs(os.path.dirname(os.path.join(card, rel)), exist_ok=True)
                os.link(os.path.join(top, n), os.path.join(card, rel))
        want, got = self.tried("bluray", disc), self.tried("bluray", os.path.dirname(os.path.dirname(os.path.dirname(card))))
        self.assertEqual(got.pop("folder"), "PRIVATE/AVCHD/BDMV")
        want.pop("folder")
        self.assertEqual(got, want)
        # the copies in BACKUP
        with open(os.path.join(disc, "BDMV", "index.bdmv"), "wb") as f:
            f.write(b"INDX0200")
        got = self.tried("bluray", disc)
        self.assertIn("BACKUP", got["notes"][0])


if __name__ == "__main__":
    unittest.main()
