"""A track of forced subtitles (`subtitles[].forced`, DECISIONS §241): its
subtitles are shown even with subtitles off. On a DVD each subpicture is
forced (spumux's force="yes", the unit's forced start command) and the
stream's attributes say "forced" (vtskit 0.7.0's Subpicture.content); on a
Blu-ray each PGS composition object carries the forced flag (bdmvkit
0.10.0). With no default track the disc starts with the forced track
selected and subtitles off."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import author, bluray, tools
from oncemore.project import build_project

from .helpers import have, run_cli

try:
    from . import dvdnav_sim
    LIBDVDNAV = dvdnav_sim.load_library()
except Exception:  # pragma: no cover
    LIBDVDNAV = None
try:
    from . import bluray_sim
    LIBBLURAY = bluray_sim.load_library()
except Exception:  # pragma: no cover
    LIBBLURAY = None


def project(subs, disc=None):
    return build_project({"version": 1, "disc": {"label": "T", "standard": "NTSC", "aspect": "16:9",
                                                 **(disc or {})},
                          "titles": [{"id": "t", "source": "a.mp4", "subtitles": subs}]},
                         "/x/project.oncemore.json", check_files=False)


class TestProject(unittest.TestCase):
    def test_parsed(self):
        p = project([{"file": "a.srt"}, {"file": "b.srt", "forced": True}])
        self.assertEqual([s.forced for s in p.titles[0].subtitles], [False, True])
        self.assertEqual(p.forced_streams, {1})

    def test_dvd_first_play_selects_the_forced_track(self):
        # stream 1 selected, subtitles off (no 64)
        self.assertEqual(author.start_streams(project([{"file": "a.srt"}, {"file": "b.srt", "forced": True}])),
                         "subtitle = 1; ")
        # also over subtitles_off (still off); a default track wins
        self.assertEqual(author.start_streams(project([{"file": "a.srt"}, {"file": "b.srt", "forced": True}],
                                                      {"subtitles_off": True})), "subtitle = 1; ")
        self.assertEqual(author.start_streams(project([{"file": "a.srt", "default": True},
                                                       {"file": "b.srt", "forced": True}])), "subtitle = 64; ")
        # without one, as before
        self.assertEqual(author.start_streams(project([{"file": "a.srt"}])), "")

    def test_schema(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for path in ("schema/project.schema.json", "oncemore/project.schema.json"):
            with open(os.path.join(here, path), encoding="utf-8") as f:
                item = json.load(f)["$defs"]["title"]["properties"]["subtitles"]["items"]
            self.assertEqual(item["properties"]["forced"]["type"], "boolean")


class TestApp(unittest.TestCase):
    def test_checkbox(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, "oncemore", "gui", "static", "app.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn('data-k="forced" ${s.forced ? "checked" : ""}', js)
        self.assertIn('if (k === "forced") { if (inp.checked) list[i].forced = true; else delete list[i].forced; }',
                      js.replace("else if", "if"))
        self.assertEqual(js.count("sub_forced:"), 2)          # English and Japanese
        self.assertEqual(js.count("sub_forced_hint:"), 2)


def make_media(d):
    ff = ["ffmpeg", "-v", "error", "-y"]
    subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30000/1001:duration=3",
                         "-f", "lavfi", "-i", "sine=f=440:d=3", "-c:v", "mpeg4", "-c:a", "aac",
                         "-shortest", os.path.join(d, "a.mp4")], check=True)
    for name, text in (("a.srt", "Hello"), ("b.srt", "EXIT")):
        with open(os.path.join(d, name), "w") as f:
            f.write(f"1\n00:00:00,300 --> 00:00:02,500\n{text}\n")
    with open(os.path.join(d, "project.oncemore.json"), "w") as f:
        json.dump({"version": 1, "disc": {"label": "FORCED", "standard": "NTSC", "aspect": "16:9"},
                   "titles": [{"id": "t", "source": "a.mp4",
                               "subtitles": [{"file": "a.srt", "lang": "en"},
                                             {"file": "b.srt", "lang": "en", "forced": True}]}]}, f)


def spu_units(vob):
    """{sub-stream: [the first unit's bytes]} of a VOB's subpicture packs."""
    out = {}
    with open(vob, "rb") as f:
        data = f.read()
    for s in range(0, len(data), 2048):
        pack = data[s:s + 2048]
        stuffing = pack[13] & 7
        pes = 14 + stuffing
        if pack[pes:pes + 4] != b"\x00\x00\x01\xbd":
            continue
        length = int.from_bytes(pack[pes + 4:pes + 6], "big")
        head = pack[pes + 8]
        body = pack[pes + 9 + head:pes + 6 + length]
        sub = body[0]
        if 0x20 <= sub < 0x40:
            out.setdefault(sub, bytearray()).extend(body[1:])
    return {k: bytes(v[:int.from_bytes(v[:2], "big")]) for k, v in out.items()}


def first_command(unit):
    """The first command of a unit's first control sequence (0x00 forced
    start, 0x01 start)."""
    ctrl = int.from_bytes(unit[2:4], "big")
    return unit[ctrl + 4]


@unittest.skipUnless(have("ffmpeg"), "needs ffmpeg")
class TestDvd(unittest.TestCase):
    def test_forced_stream(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-forced-dvd-")
        self.addCleanup(shutil.rmtree, tmp, True)
        make_media(tmp)
        out = os.path.join(tmp, "out")
        rc, o, err = run_cli("build", tmp, "-o", out, "--format", "dvd", "--fast")
        self.assertEqual(rc, 0, err + o)
        vts = os.path.join(out, "VIDEO_TS")
        units = spu_units(os.path.join(vts, "VTS_01_1.VOB"))
        self.assertEqual(sorted(units), [0x20, 0x21])
        self.assertEqual(first_command(units[0x20]), 0x01)     # an ordinary subtitle
        self.assertEqual(first_command(units[0x21]), 0x00)     # forced
        with open(os.path.join(vts, "VTS_01_0.IFO"), "rb") as f:
            ifo = f.read()
        # the title's subpicture attributes: stream 2's code extension 9 (forced)
        self.assertEqual(ifo[0x256 + 5], 0)
        self.assertEqual(ifo[0x25C + 5], 9)
        if LIBDVDNAV:
            with dvdnav_sim.DvdSim(out, LIBDVDNAV) as d:
                self.assertEqual(d.wait_title(), (1, 1))
                self.assertEqual(d.active_subtitle(), (1, False))   # stream 2 selected, off


@unittest.skipUnless(have("ffmpeg") and LIBBLURAY, "needs ffmpeg and libbluray")
class TestBluray(unittest.TestCase):
    def test_forced_stream(self):
        from oncemore._vendor.bdmvkit import pgs
        tmp = tempfile.mkdtemp(prefix="oncemore-forced-bd-")
        self.addCleanup(shutil.rmtree, tmp, True)
        make_media(tmp)
        out = os.path.join(tmp, "out")
        rc, o, err = run_cli("build", tmp, "-o", out, "--format", "bluray", "--fast")
        self.assertEqual(rc, 0, err + o)
        clip = os.path.join(out, "BDMV", "STREAM", "00001.m2ts")
        flags = []
        for k in range(2):
            sup = os.path.join(tmp, f"{k}.sup")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", clip, "-map", f"0:s:{k}", "-c", "copy",
                            sup], check=True)
            with open(sup, "rb") as f:
                flags.append(set(pgs.forced_flags(f.read())))
        self.assertEqual(flags, [{False}, {True}])
        with bluray_sim.Disc(LIBBLURAY, out) as disc:
            events = disc.play()
        start = events.index(("title", 1))
        self.assertIn(("subtitle_stream", 2), events[start:])
        self.assertNotIn(("subtitles_shown", 1), events)

    def test_without_forced_as_before(self):
        # a project without `forced` gives bdmvkit the Subtitle it gave it before
        p = project([{"file": "a.srt", "default": True}])
        sub = bluray.program(p).titles[0].subtitles[0]
        self.assertTrue(sub.default)
        self.assertFalse(getattr(sub, "forced", False))


if __name__ == "__main__":
    unittest.main()
