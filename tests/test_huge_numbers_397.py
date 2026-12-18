"""Numbers too large for the machine or the format are validation errors
that name the field, never a crash (DECISIONS §397): an integer past what a
64-bit float holds (math.isfinite raised OverflowError), one of more digits
than Python reads (int() and json.load raised ValueError), a navigation
script's number past 4300 digits, a time string past a float's range, and a
chapter menu size that measures as infinity."""

import json
import os
import shutil
import tempfile
import unittest

from oncemore import navscript, schemalite
from oncemore.errors import ProjectError
from oncemore.project import build_project, format_time, load_project, parse_time
from oncemore.request import read_request

from .helpers import ROOT, run_cli

BASIC = os.path.join(ROOT, "examples", "basic", "project.oncemore.json")
REQUEST = os.path.join(ROOT, "examples", "request", "request.json")
HUGE = 10 ** 400                     # (the 1 and 400 zeros of the report)
LONG = "1" + "0" * 5000              # (more digits than int() reads)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def basic():
    with open(BASIC, encoding="utf-8") as f:
        return json.load(f)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-huge-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write(self, data=None, text=None, name="project.oncemore.json"):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text if text is not None else json.dumps(data))
        return path

    def issues(self, data):
        with self.assertRaises(ProjectError) as cm:
            build_project(data, BASIC, check_files=False)
        return {i["path"]: i["message"] for i in cm.exception.issues}


class TestSchema(Base):
    def test_integer_past_a_float(self):
        for value in (HUGE, -HUGE):
            d = basic()
            d["disc"]["thumbnail_offset"] = value
            got = self.issues(d)
            self.assertIn("disc.thumbnail_offset", got)
            self.assertTrue(got["disc.thumbnail_offset"].startswith("too large"))

    def test_minimum_and_maximum(self):
        for schema in ({"type": "integer", "maximum": 5}, {"type": "number", "minimum": 0},
                       {"type": "integer"}):
            self.assertEqual(schemalite.validate(HUGE, schema), [("(root)", schemalite.TOO_LARGE)])
        # (the largest float is still a number, and compared as before)
        self.assertEqual(schemalite.validate(1.7e308, {"type": "number", "maximum": 5}),
                         [("(root)", "must be <= 5")])
        self.assertEqual(schemalite.validate(2 ** 64, {"type": "integer"}), [])

    def test_more_digits_than_python_reads(self):
        text = read(BASIC).replace(
            '"disc": {', f'"disc": {{"thumbnail_offset": {LONG},', 1)
        path = self.write(text=text)
        with self.assertRaises(ProjectError) as cm:
            load_project(path, check_files=False)
        self.assertEqual(cm.exception.code, "schema_invalid")
        [i] = cm.exception.issues
        self.assertEqual(i["path"], "disc.thumbnail_offset")
        self.assertIn("5001 digits", i["message"])
        self.assertTrue(i["message"].startswith("too large"))

    def test_build_request(self):
        text = read(REQUEST).replace('"time": 3', f'"time": -{LONG}')
        with self.assertRaises(ProjectError) as cm:
            read_request(self.write(text=text, name="request.json"))
        self.assertEqual([i["path"] for i in cm.exception.issues], ["titles[0].chapters[1].time"])
        with open(REQUEST, encoding="utf-8") as f:
            d = json.load(f)
        d["titles"][0]["chapters"][1]["time"] = HUGE
        with self.assertRaises(ProjectError) as cm:
            read_request(self.write(d, name="request2.json"))
        self.assertTrue(any(i["message"] == schemalite.TOO_LARGE for i in cm.exception.issues))


class TestScripts(Base):
    def test_number_of_4301_digits(self):
        text = "$x = " + "1" * 4301 + "; play stop;"
        with self.assertRaises(navscript.ScriptError) as cm:
            navscript.parse(text)
        self.assertEqual(str(cm.exception), "1111111111… (4301 digits) is not 0 to 65535: "
                                            "a DVD register holds 16 bits")
        d = basic()
        d["scripts"] = {"s1": text}
        self.assertIn("4301 digits", self.issues(d)["scripts.s1"])

    def test_register_range_kept(self):
        for text in ("$x = 70000; play stop;", "$x = 1000000; play stop;"):
            with self.assertRaisesRegex(navscript.ScriptError, "is not 0 to 65535"):
                navscript.parse(text)
        # (leading zeros are the same number, as int() read them)
        self.assertEqual(navscript.parse("$x = " + "0" * 5000 + "7; play stop;")[0].value,
                         navscript.Num(7))
        self.assertEqual(navscript.parse("if (s016 == 1) play stop; play stop;")[0].cond.left,
                         navscript.Param(16))

    def test_parameter_of_5000_digits(self):
        with self.assertRaisesRegex(navscript.ScriptError, r"\(5000 digits\): the player's "
                                                           "parameters are s0 to s23"):
            navscript.parse("if (s" + "1" * 5000 + " == 1) play stop; play stop;")


class TestLater(Base):
    def test_time_string_past_a_float(self):
        with self.assertRaisesRegex(ValueError, "too large for a number of seconds"):
            parse_time("1" + "0" * 400)
        d = basic()
        d["titles"][0]["in"] = "1" + "0" * 400
        self.assertIn("too large for a number of seconds", self.issues(d)["titles[0].in"])

    def test_time_near_the_largest_float(self):
        self.assertTrue(format_time(1e308).endswith(".000"))
        self.assertEqual(format_time(1.5), "0:00:01.500")
        d = basic()
        d["titles"][0]["in"] = 1e308
        build_project(d, BASIC, check_files=False)

    def test_bitrate_string_past_a_float(self):
        many = "9" * 400
        for where, put in (
                ("disc.video_bitrate", lambda d: d["disc"].__setitem__("video_bitrate", many + "M")),
                ("titles[0].video_bitrate",
                 lambda d: d["titles"][0].__setitem__("video_bitrate", many + "M")),
                ("titles[0].audio.bitrate",
                 lambda d: d["titles"][0].setdefault("audio", {}).__setitem__("bitrate", many + "k")),
                ("disc.web.audio_bitrate",
                 lambda d: d["disc"].setdefault("web", {}).__setitem__("audio_bitrate", many + "k"))):
            with self.subTest(where):
                d = basic()
                put(d)
                got = self.issues(d)
                self.assertIn("(401 characters)': too large", got[where])

    def test_chapter_number_of_5000_digits(self):
        d = basic()
        d["menus"][0]["buttons"][0]["action"] = "chapter:t1:" + "1" * 5000
        self.assertIn("has only 3 chapters", self.issues(d)["menus[0].buttons[0].action"])
        d = basic()
        d["playlists"] = [{"id": "p", "items": ["t1:" + "1" * 5000 + "-" + "1" * 5000]}]
        self.assertIn("a title has at most 999 chapters", self.issues(d)["playlists[0].items[0]"])

    def test_nav_size_that_measures_infinite(self):
        d = basic()
        d["titles"][0]["auto_chapter_menu"] = {"nav_size": 10 ** 308}
        self.assertIn("titles[0].auto_chapter_menu", self.issues(d))


class TestCommandLine(Base):
    def test_exit_code_is_validation(self):
        cases = []
        d = basic()
        d["disc"]["thumbnail_offset"] = HUGE
        cases.append(("disc.thumbnail_offset: too large", self.write(d, name="a.oncemore.json")))
        d = basic()
        d["scripts"] = {"s1": "$x = " + "1" * 4301 + "; play stop;"}
        cases.append(("scripts.s1: 1111111111… (4301 digits) is not 0 to 65535",
                      self.write(d, name="b.oncemore.json")))
        text = read(BASIC).replace(
            '"disc": {', f'"disc": {{"thumbnail_offset": {LONG},', 1)
        cases.append(("disc.thumbnail_offset: too large", self.write(text=text,
                                                                     name="c.oncemore.json")))
        for said, path in cases:
            with self.subTest(said):
                code, out, err = run_cli("validate", "--no-media", path)
                self.assertEqual(code, 2, err)
                self.assertNotIn("Traceback", err)
                self.assertIn(said, err)


class TestGuiServer(Base):
    def setUp(self):
        super().setUp()
        from .test_gui import GuiServer
        self.write(basic())
        self.s = GuiServer(self.tmp)
        self.addCleanup(self.s.close)

    def test_save_and_check(self):
        d = basic()
        d["disc"]["thumbnail_offset"] = HUGE
        d["scripts"] = {"s1": "$x = " + "1" * 4301 + "; play stop;"}
        code, r = self.s.call("/api/project", "PUT", {"project": d})
        self.assertEqual(code, 200, r)
        self.assertFalse(r["check"]["valid"])
        self.assertIn("disc.thumbnail_offset", [i["path"] for i in r["check"]["issues"]])
        code, r = self.s.call("/api/validate", "POST", {})
        self.assertEqual(code, 422, r)
        self.assertIn("disc.thumbnail_offset", [i["path"] for i in r["issues"]])

    def test_more_digits_than_python_reads(self):
        raw = ('{"project": ' + json.dumps(basic()).replace(
            '"disc": {', f'"disc": {{"thumbnail_offset": {LONG},', 1) + "}").encode()
        code, r = self.s.call("/api/project", "PUT", raw=raw,
                              headers={"Content-Type": "application/json"})
        self.assertEqual(code, 422, r)
        self.assertEqual([i["path"] for i in r["issues"]], ["project.disc.thumbnail_offset"])
        self.assertIn("5001 digits", r["issues"][0]["message"])


if __name__ == "__main__":
    unittest.main()
