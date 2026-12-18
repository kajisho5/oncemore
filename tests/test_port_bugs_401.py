"""Input the Rust port found that stopped oncemore with Python's own errors
(DECISIONS §401): each is now an oncemore error, or does what a player does.

* simulate: `seek` with no seconds, `select:²`, `seek:inf`, and End on a
  title whose end plays it again (it played on for ever);
* request and a project file: a file that is not UTF-8, a folder given as
  the file;
* pulldown: a program stream broken halfway is left as it was, and an empty
  elementary stream is no error;
* layerbreak: a program chain, program or cell number 0 (or past its table)
  and damaged IFO files.
"""

import json
import os
import shutil
import struct
import tempfile
import threading
import unittest

from oncemore import layerbreak, pulldown
from oncemore import request as requestmod
from oncemore.errors import OncemoreError, ProjectError
from oncemore.project import build_project
from oncemore.scaffold import sample_project
from oncemore.simulate import SimError, Simulator

from .helpers import run_cli
from .test_dvd_flags import pack, picture, stream


def project(data):
    return build_project(data, "/virtual/project.oncemore.json", check_files=False)


def in_time(test, fn, seconds=20):
    """fn(), failing the test (not hanging it) when it does not return."""
    out = {}

    def run():
        try:
            out["value"] = fn()
        except BaseException as e:          # (handed back to the test)
            out["error"] = e

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(seconds)
    if t.is_alive():
        test.fail(f"did not return in {seconds} s")
    if "error" in out:
        raise out["error"]
    return out.get("value")


class TestSimulate(unittest.TestCase):
    def sim(self, **disc):
        d = sample_project()
        d["disc"].update(disc)
        p = project(d)
        return p, Simulator(p)

    def test_seek_without_seconds(self):
        p, sim = self.sim(first_play="title:t1")
        s = sim.start()
        with self.assertRaises(SimError) as cm:
            sim.press(s, "seek")
        self.assertIn("seek:<seconds", str(cm.exception))
        for key in ("seek:inf", "seek:nan", "seek:-inf", "seek:x"):
            with self.subTest(key=key), self.assertRaises(SimError) as cm:
                sim.press(s, key)
            self.assertIn("seconds into the title", str(cm.exception))
        sim.press(s, "seek:5")
        self.assertEqual(s["time"], 5.0)

    def test_select_a_digit_int_does_not_read(self):
        p, sim = self.sim()
        s = sim.start()
        self.assertEqual(s["domain"], "menu")
        for key in ("select:²", "select:①", "number:²", "²"):
            with self.subTest(key=key), self.assertRaises(SimError):
                sim.press(s, key)
        sim.press(s, "select:2")
        self.assertEqual(s["button"], 2)

    def test_end_on_a_title_that_plays_itself_again(self):
        d = sample_project()
        d["disc"]["first_play"] = "title:t1"
        d["titles"][0]["end_action"] = "title:t1"
        p = project(d)
        sim = Simulator(p)
        s = sim.start()
        sim.press(s, "next")
        in_time(self, lambda: sim.press(s, "end"))
        self.assertEqual(sim.view(s), ("title", p.titles[0].global_number, 1))
        self.assertIn("plays it again and again", s["log"][-1])
        # (again: the same)
        in_time(self, lambda: sim.press(s, "end"))
        self.assertEqual(s["chapter"], 1)

    def test_end_still_plays_a_counted_repeat_through(self):
        """A title a script plays three times, then the menu: End goes
        through all three (the registers differ each time) to the menu."""
        d = sample_project()
        d["disc"]["first_play"] = "title:t1"
        d["scripts"] = {"thrice": "$n += 1; if ($n < 3) { play title:t1; } play menu:main;"}
        d["titles"][0]["end_action"] = "commands:thrice"
        p = project(d)
        sim = Simulator(p)
        s = sim.start()
        in_time(self, lambda: sim.press(s, "end"))
        self.assertEqual(s["domain"], "menu")
        self.assertEqual(s["vars"], {"n": 3})

    def test_cli_says_it(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-401-")
        self.addCleanup(shutil.rmtree, tmp, True)
        # (seek on the title it starts with, select:² on the menu)
        for key, first in (("seek", "title:t1"), ("select:²", "menu:main")):
            d = sample_project()
            d["disc"]["first_play"] = first
            path = os.path.join(tmp, "project.oncemore.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(d, f)
            with self.subTest(key=key):
                code, out, err = run_cli("simulate", path, "--simple-layout", "--keys", key)
                self.assertEqual(code, 1, err)
                self.assertNotIn("Traceback", err)
                self.assertIn(key, err)


class TestRequest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-401-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_not_utf8(self):
        path = os.path.join(self.tmp, "request.json")
        with open(path, "wb") as f:
            f.write(b'{"label": "\xff\xfe"}')
        with self.assertRaises(ProjectError) as cm:
            requestmod.read_request(path)
        self.assertIn("not UTF-8", cm.exception.message)
        code, out, err = run_cli("request", path)
        self.assertEqual(code, 2, err)
        self.assertNotIn("Traceback", err)

    def test_a_folder(self):
        path = os.path.join(self.tmp, "request.json")
        os.mkdir(path)
        with self.assertRaises(OncemoreError) as cm:
            requestmod.read_request(path)
        self.assertIn("is a folder", cm.exception.message)
        code, out, err = run_cli("request", path)
        self.assertEqual(code, 1, err)
        self.assertNotIn("Traceback", err)


class TestProjectFile(unittest.TestCase):
    """The same two for a project file: an oncemore error, not a traceback."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-401-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_not_utf8(self):
        from oncemore.project import read_json
        path = os.path.join(self.tmp, "project.oncemore.json")
        with open(path, "wb") as f:
            f.write(b'{"version": 1, "disc": {"label": "\x83e\x83X\x83g"}}')  # Shift_JIS
        with self.assertRaises(ProjectError) as cm:
            read_json(path)
        self.assertEqual(cm.exception.code, "project_not_utf8")
        code, out, err = run_cli("validate", self.tmp)
        self.assertNotEqual(code, 0, err)
        self.assertIn("not UTF-8", err)
        self.assertNotIn("Traceback", err)

    def test_a_folder_in_its_place(self):
        from oncemore.project import read_json
        path = os.path.join(self.tmp, "project.oncemore.json")
        os.mkdir(path)
        with self.assertRaises(ProjectError) as cm:
            read_json(path)
        self.assertEqual(cm.exception.code, "project_unreadable")
        code, out, err = run_cli("validate", self.tmp)
        self.assertNotEqual(code, 0, err)
        self.assertIn("cannot be read", err)
        self.assertNotIn("Traceback", err)


class TestPulldown(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-401-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_broken_halfway_left_as_it_was(self):
        es = stream(1, [picture(0, 0, 1)] * 4)
        good = pack([es[:len(es) // 2], es[len(es) // 2:]])
        # (two packs of a progressive sequence, then bytes that are no pack)
        broken = good[:-4] + b"\x12\x34\x56\x78" * 8 + b"\x00\x00\x01\xb9"
        path = os.path.join(self.tmp, "v.mpg")
        with open(path, "wb") as f:
            f.write(broken)
        with self.assertRaises(OncemoreError) as cm:
            pulldown.progressive_program_stream(path)
        self.assertIn("left as it was", cm.exception.message)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), broken)
        # (the same stream, whole, is changed as before)
        with open(path, "wb") as f:
            f.write(good)
        self.assertEqual(pulldown.progressive_program_stream(path), 12)

    def test_empty_elementary_stream(self):
        path = os.path.join(self.tmp, "v.m2v")
        open(path, "wb").close()
        self.assertEqual(pulldown.patch_file(path), 0)
        self.assertEqual(os.path.getsize(path), 0)


# -- IFO files, written by the test --------------------------------------------

def vts_ifo(chapters, programs=2, cells=2, vobs=1):
    """A VTS_NN_0.IFO with one title whose chapters are `chapters`
    [(program chain, program)], one program chain of `programs` programs
    (program k starts at cell k) and `cells` cells (cell k at sector 100 * k).
    Its PTT table is sector 1, its PGCIT sector 2."""
    ifo = bytearray(3 * 2048 + 2048)
    ifo[:12] = b"DVDVIDEO-VTS"
    struct.pack_into(">III", ifo, 0xC4, vobs, 1, 2)
    ptt = 2048
    entries = b"".join(struct.pack(">HH", c, pg) for c, pg in chapters)
    struct.pack_into(">HHII", ifo, ptt, 1, 0, 12 + len(entries) - 1, 12)
    ifo[ptt + 12:ptt + 12 + len(entries)] = entries
    pgcit = 4096
    struct.pack_into(">HHIII", ifo, pgcit, 1, 0, 2047, 0x81000000, 16)
    pgc = pgcit + 16
    ifo[pgc + 2], ifo[pgc + 3] = programs, cells
    struct.pack_into(">HH", ifo, pgc + 0xE6, 0xEC, 0xEC + 8)
    for k in range(programs):
        ifo[pgc + 0xEC + k] = k + 1
    for k in range(cells):
        struct.pack_into(">I", ifo, pgc + 0xEC + 8 + 24 * k + 8, 100 * (k + 1))
    return bytes(ifo)


def vmg_ifo(titlesets=(1,)):
    vmg = bytearray(2 * 2048)
    vmg[:12] = b"DVDVIDEO-VMG"
    struct.pack_into(">I", vmg, 0xC4, 1)
    struct.pack_into(">H", vmg, 2048, len(titlesets))
    for k, v in enumerate(titlesets):
        o = 2048 + 8 + 12 * k
        vmg[o + 6], vmg[o + 7] = v, 1
        struct.pack_into(">I", vmg, o + 8, 1000 * v)
    return bytes(vmg)


class TestLayerBreak(unittest.TestCase):
    def test_as_written(self):
        self.assertEqual(layerbreak.chapter_cells(vts_ifo([(1, 1), (1, 2)])),
                         [(1, 1, 100), (1, 2, 200)])
        self.assertEqual(layerbreak.chapters({"VIDEO_TS.IFO": vmg_ifo(),
                                              "VTS_01_0.IFO": vts_ifo([(1, 1), (1, 2)])}),
                         [(1, 1, 1, 1101), (1, 1, 2, 1201)])

    def test_number_zero_or_past_the_table(self):
        cases = {"program chain 0": vts_ifo([(0, 1)]),
                 "program chain 2": vts_ifo([(2, 1)]),
                 "program 0": vts_ifo([(1, 0)]),
                 "program 3": vts_ifo([(1, 3)]),
                 "cell 0": bytes(bytearray(vts_ifo([(1, 1)]))[:4096 + 16 + 0xEC] + b"\x00"
                                 + vts_ifo([(1, 1)])[4096 + 16 + 0xEC + 1:]),
                 "cell 3": vts_ifo([(1, 2)], programs=2, cells=1)}
        for why, ifo in cases.items():
            with self.subTest(why), self.assertRaises(OncemoreError) as cm:
                layerbreak.chapter_cells(ifo, "VTS_01_0.IFO")
            self.assertIn("VTS_01_0.IFO is damaged", cm.exception.message)
            self.assertIn("numbered from 1", cm.exception.message)

    def test_damaged(self):
        whole = vts_ifo([(1, 1), (1, 2)])
        for cut in (14, 0xC6, 2050, 4100, 4096 + 16 + 0xE7, 4096 + 16 + 0xEC + 8 + 10):
            with self.subTest(cut=cut), self.assertRaises(OncemoreError) as cm:
                layerbreak.chapter_cells(whole[:cut], "VTS_01_0.IFO")
            self.assertIn("VTS_01_0.IFO", cm.exception.message)
        vmg = vmg_ifo()
        for ifos in ({"VIDEO_TS.IFO": vmg},                                 # no VTS_01_0.IFO
                     {"VTS_01_0.IFO": whole},                               # no VIDEO_TS.IFO
                     {"VIDEO_TS.IFO": vmg[:2050], "VTS_01_0.IFO": whole},
                     {"VIDEO_TS.IFO": vmg, "VTS_01_0.IFO": whole[:0xC6]}):
            with self.subTest(sorted((k, len(v)) for k, v in ifos.items())), \
                    self.assertRaises(OncemoreError):
                layerbreak.chapters(ifos)

    def test_damaged_image(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-401-")
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, "disc.iso")
        pvd = bytearray(2048)
        pvd[:6] = b"\x01CD001"
        root = bytearray(34)
        struct.pack_into("<I", root, 2, 18)          # (both-endian: the big half is read)
        struct.pack_into(">I", root, 6, 18)
        struct.pack_into(">I", root, 14, 2048)
        pvd[156:190] = root
        directory = bytes([20]) + b"\x00" * 19         # (a record too short for its name)
        with open(path, "wb") as f:
            f.write(b"\x00" * 16 * 2048 + bytes(pvd) + b"\x00" * 2048 + directory)
        with self.assertRaises(OncemoreError) as cm:
            layerbreak.iso_chapters(path)
        self.assertIn("damaged", cm.exception.message)


if __name__ == "__main__":
    unittest.main()
