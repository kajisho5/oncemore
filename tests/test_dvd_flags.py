"""What the DVD audit of 1.6.6 found in oncemore's own streams (DECISIONS §196).

* Progressive pictures (a 25p or 29.97p title, every menu) are flagged as
  progressive frames in an interlaced sequence (progressive_sequence 0), as
  a DVD's video is; the picture itself is not touched.
* A chapter's key frame is the picture its cell starts on: a chapter time
  written rounded up made the next picture the key frame on NTSC.
* A long show whose picture gets less than about 4.5 Mbit/s is said to be
  at risk of blocking, in the check (and the app, in its language).
"""

import glob
import io
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from fractions import Fraction

from oncemore import build, encode, pulldown, report, tools
from oncemore.project import build_project, chapter_points
from oncemore.scaffold import sample_project

from .helpers import ROOT, have

NTSC = (30000, 1001)


# -- a program stream, written and read by the test itself ---------------------

def pack(payloads, sid=0xE0):
    """A program stream: one pack (MPEG-2 header, no stuffing) for each payload,
    the payload in one PES packet with a 3-byte PES header."""
    out = bytearray()
    for p in payloads:
        out += b"\x00\x00\x01\xba" + bytes([0x44, 0, 4, 0, 4, 1, 1, 0x89, 0xC3, 0xF8])
        out += b"\x00\x00\x01" + bytes([sid]) + struct.pack(">H", 3 + len(p)) + b"\x81\x00\x00" + p
    return bytes(out) + b"\x00\x00\x01\xb9"


def payload(stream):
    """The video PES payloads of a program stream, joined (an elementary stream)."""
    es, o = bytearray(), 0
    while o + 4 <= len(stream):
        code = stream[o + 3]
        if code == 0xBA:
            o += 14 + (stream[o + 13] & 7)
            continue
        if code == 0xB9:
            break
        n = struct.unpack(">H", stream[o + 4:o + 6])[0]
        if 0xE0 <= code <= 0xEF:
            es += stream[o + 9 + stream[o + 8]:o + 6 + n]
        o += 6 + n
    return bytes(es)


def flags(es):
    """[progressive_sequence of each sequence extension], [(top_field_first,
    repeat_first_field, progressive_frame) of each picture]."""
    seqs, pics = [], []
    for m in re.finditer(b"\x00\x00\x01\xb5", es):
        o = m.start()
        if es[o + 4] >> 4 == 1:
            seqs.append(es[o + 5] >> 3 & 1)
        elif es[o + 4] >> 4 == 8:
            pics.append((es[o + 7] >> 7, es[o + 7] >> 1 & 1, es[o + 8] >> 7))
    return seqs, pics


def i_frames(es):
    """Display numbers of the I pictures of an elementary stream."""
    out, base, in_gop = [], 0, 0
    for m in re.finditer(b"\x00\x00\x01[\x00\xb8]", es):
        o = m.start()
        if es[o + 3] == 0xB8:
            base, in_gop = base + in_gop, 0
        else:
            tr = es[o + 4] << 2 | es[o + 5] >> 6
            in_gop = max(in_gop, tr + 1)
            if es[o + 5] >> 3 & 7 == 1:
                out.append(base + tr)
    return out


SEQ = b"\x00\x00\x01\xb3" + bytes.fromhex("2d01e0341389a3f0")      # (any sequence header)


def seq_ext(progressive):
    return b"\x00\x00\x01\xb5" + bytes([0x14, 0x80 | progressive << 3, 0x00, 0x01, 0x00, 0x00])


def picture(tff, rff, pf):
    # picture header, then its coding extension: f_codes, intra_dc 8 bits, frame picture
    return (b"\x00\x00\x01\x00" + bytes([0x00, 0x0F, 0xFF, 0xF8]) +
            b"\x00\x00\x01\xb5" + bytes([0x81, 0xFF, 0x03, tff << 7 | 0x40 | rff << 1 | pf,
                                         pf << 7]) + b"\xAA" * 20)


def stream(progressive, pictures):
    gop = b"\x00\x00\x01\xb8" + bytes([0x00, 0x08, 0x00, 0x40])
    return (SEQ + seq_ext(progressive) + gop + b"".join(pictures)) * 3


class TestProgressiveFlags(unittest.TestCase):
    def patched(self, ps):
        d = tempfile.mkdtemp(prefix="oncemore-flags-")
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "v.mpg")
        with open(path, "wb") as f:
            f.write(ps)
        n = pulldown.progressive_program_stream(path)
        with open(path, "rb") as f:
            return n, f.read()

    def cuts(self, es, sizes):
        out, o = [], 0
        for s in sizes:
            out.append(es[o:o + s])
            o += s
        return out + [es[o:]]

    def test_progressive_sequence_made_interlaced(self):
        es = stream(1, [picture(0, 0, 1)] * 4)
        for sizes in ([len(es)], [5] * 40, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13], [37, 2, 29]):
            with self.subTest(sizes=sizes[:4]):
                # (start codes and their fields cut across packets in every way)
                n, out = self.patched(pack(self.cuts(es, sizes)))
                self.assertEqual(n, 12)
                seqs, pics = flags(payload(out))
                self.assertEqual(seqs, [0, 0, 0])
                self.assertEqual(pics, [(1, 0, 1)] * 12)
                # nothing else changed: the same stream with those bits as said
                want = stream(0, [picture(1, 0, 1)] * 4)
                self.assertEqual(payload(out), want)
                self.assertEqual(len(out), len(pack(self.cuts(es, sizes))))

    def test_interlaced_left_as_it_is(self):
        es = stream(0, [picture(1, 0, 0), picture(0, 0, 0)])
        ps = pack(self.cuts(es, [7] * 20))
        n, out = self.patched(ps)
        self.assertEqual((n, out), (0, ps))

    def test_other_streams_untouched(self):
        es = stream(1, [picture(0, 0, 1)])
        ps = pack([es[:30]])[:-4] + pack([es], sid=0xBD)[:-4] + pack([es[30:]])
        n, out = self.patched(ps)
        self.assertEqual(n, 3)
        self.assertIn(es, out)                        # the private stream's copy is as it was
        self.assertEqual(flags(payload(out))[0], [0, 0, 0])

    def test_ffmpeg_stream(self):
        """What ffmpeg writes for a progressive DVD encode, and what it becomes:
        the same pictures decoded, bit for bit."""
        if not have("ffmpeg"):
            self.skipTest("needs ffmpeg")
        d = tempfile.mkdtemp(prefix="oncemore-flags-")
        self.addCleanup(shutil.rmtree, d, True)
        for target, rate in (("ntsc-dvd", "30000/1001"), ("pal-dvd", "25")):
            with self.subTest(target=target):
                src = os.path.join(d, f"{target}.mpg")
                size = "720x480" if target == "ntsc-dvd" else "720x576"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                                f"testsrc2=s={size}:r={rate}:d=2", "-target", target, src],
                               check=True)
                with open(src, "rb") as f:
                    before = f.read()
                self.assertEqual(flags(payload(before))[0][0], 1)   # (what 1.6.6 left)
                decode = ["ffmpeg", "-v", "error", "-i", src, "-map", "0:v", "-f", "framemd5", "-"]
                frames = subprocess.run(decode, capture_output=True, check=True).stdout
                pulldown.progressive_program_stream(src)
                with open(src, "rb") as f:
                    after = f.read()
                seqs, pics = flags(payload(after))
                self.assertEqual(set(seqs), {0})
                self.assertEqual(set(pics), {(1, 0, 1)})
                self.assertEqual(subprocess.run(decode, capture_output=True, check=True).stdout,
                                 frames)


class TestCopiedPictureKept(unittest.TestCase):
    def test_only_encoded_pictures_are_flagged(self):
        """A picture copied as it is (transcode false) keeps its stream bit
        for bit; one oncemore encodes gets the flags."""
        import types
        from unittest import mock
        for transcode, want in ((False, []), (True, ["/w/t.mpg"])):
            with self.subTest(transcode=transcode):
                seen = []
                with mock.patch.object(encode, "_encode_title", lambda *a, **k: None), \
                        mock.patch.object(pulldown, "progressive_program_stream", seen.append):
                    encode.encode_title(types.SimpleNamespace(transcode=transcode), {}, None,
                                        0, "/w/t.mpg", "/w")
                self.assertEqual(seen, want)


class TestKeyFrameTimes(unittest.TestCase):
    def test_never_after_the_frame(self):
        """Every NTSC frame time over two hours is written at or before the
        frame, and less than a microsecond before it."""
        for f in range(1, 216000, 7):
            exact = Fraction(f * 1001, 30000)
            written = Fraction(encode.key_frame_list([f * 1001 / 30000]))
            self.assertLessEqual(written, exact, f)
            self.assertLess(exact - written, Fraction(1, 1_000_000), f)

    def test_rounded_up_before(self):
        # (what 1.6.6 wrote for frame 5395: after the frame, so the next was the key)
        t = 5395 * 1001 / 30000
        self.assertGreater(Fraction(f"{t:.6f}"), Fraction(5395 * 1001, 30000))
        self.assertEqual(encode.key_frame_list([t]), "180.013166")

    def test_times_that_were_right_are_unchanged(self):
        self.assertEqual(encode.key_frame_list([8.008, 15.6156, 0.5]), "8.008000,15.615600,0.500000")

    def test_the_encoders_use_it(self):
        import inspect
        from oncemore import bluray
        self.assertIn("key_frame_list(keys)", inspect.getsource(encode._video_args))
        self.assertIn("key_frame_list(keys)", inspect.getsource(bluray.stream_video_args))


class TestLowRateWarning(unittest.TestCase):
    DVD5 = 4_700_000_000

    def plan(self, hours, bigger="DVD9", fixed=None, audio=192_000):
        return encode.plan_bitrate([(hours * 3600, audio)], self.DVD5, fixed=fixed, bigger=bigger)

    def test_two_and_a_half_and_three_hours(self):
        for hours in (2.5, 3):
            with self.subTest(hours=hours):
                p = self.plan(hours)
                self.assertGreater(p["video_bps"], encode.LOW_QUALITY_BPS)
                self.assertLess(p["video_bps"], encode.WATCHABLE_BPS)
                [w] = p["warnings"]
                self.assertIn("blocky", w)
                self.assertIn("use a DVD9 disc or split the show over two discs", w)
                self.assertEqual(p["warning_codes"][w]["code"], "low_rate_bigger")
                self.assertEqual(p["warning_codes"][w]["params"]["bigger"], "DVD9")

    def test_on_a_dvd9_only_splitting(self):
        p = self.plan(3, bigger=None)
        [w] = p["warnings"]
        self.assertNotIn("DVD9", w)
        self.assertEqual(p["warning_codes"][w]["code"], "low_rate")

    def test_not_for_a_shorter_show(self):
        for hours in (1, 1.5, 2):
            self.assertEqual(self.plan(hours)["warnings"], [])

    def test_not_for_a_rate_the_person_chose(self):
        self.assertEqual(self.plan(1, fixed=4_000_000)["warnings"], [])

    def test_below_three_as_before(self):
        p = self.plan(4.2)
        self.assertLess(p["video_bps"], encode.LOW_QUALITY_BPS)
        self.assertEqual(p["warnings"], [f"average video bitrate is only {p['video_bps'] / 1e6:.2f} "
                                         "Mbit/s; expect visible compression artefacts"])
        self.assertEqual(p["warning_codes"], {})

    def test_app_says_it(self):
        with open(os.path.join(ROOT, "oncemore", "gui", "static", "app.js"), encoding="utf-8") as f:
            js = f.read()
        ja = js.index("const I18N") + js[js.index("const I18N"):].index("\n  ja: {")
        for key in ("warn_low_rate", "warn_low_rate_bigger"):
            self.assertIn(f"    {key}: \"", js[:ja])
            self.assertIn(f"    {key}: \"", js[ja:])
        # (each through warnLi, which puts the way to its place beside the words; §510)
        self.assertIn("warnLi(w, s.warning_codes)", js)
        self.assertIn("warnText(w, codes)", js[js.index("const warnLi ="):].split("\n", 1)[0])

    def test_summary_carries_the_codes(self):
        import inspect
        self.assertIn('"warning_codes": dict(plan.get("warning_codes") or {})',
                      inspect.getsource(build.summary))


# -- a disc ------------------------------------------------------------------------

TOOLS_OK = have("ffmpeg", "ffprobe") and tools.has_drawtext()
# chapters on frames whose times %.6f rounded up (one in three at 29.97)
CHAPTER_FRAMES = (151, 211, 301, 391)


def video_es(vob):
    with open(vob, "rb") as f:
        return payload(f.read())


def cell_start_ptm(ifo, vob):
    """The start time (90 kHz, from the title's first) of each cell of the
    first title's program chain: the cell's first sector is a VOBU, whose
    PCI says when it starts (dvdinfo ifo_vts.html, pgc.html, pci_pkt.html)."""
    with open(ifo, "rb") as f:
        data = f.read()
    pgcit = struct.unpack(">I", data[0xCC:0xD0])[0] * 2048
    pgc = pgcit + struct.unpack(">I", data[pgcit + 12:pgcit + 16])[0]
    cells = data[pgc + 3]
    playback = pgc + struct.unpack(">H", data[pgc + 0xE8:pgc + 0xEA])[0]
    with open(vob, "rb") as f:
        disc = f.read()
    out = []
    for k in range(cells):
        sector = struct.unpack(">I", data[playback + 24 * k + 8:playback + 24 * k + 12])[0]
        s = disc[sector * 2048:(sector + 1) * 2048]
        i = s.index(b"\x00\x00\x01\xbf")
        out.append(struct.unpack(">I", s[i + 7 + 12:i + 7 + 16])[0])
    return [t - out[0] for t in out]


@unittest.skipUnless(TOOLS_OK, "needs ffmpeg (drawtext) and ffprobe")
class TestDisc(unittest.TestCase):
    """An NTSC disc with a 29.97p title and a still menu, built as a person would."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="oncemore-196-")
        src = os.path.join(cls.dir, "show.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=1280x720:r=30000/1001:d=16", "-f", "lavfi", "-i",
                        "sine=d=16", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt",
                        "yuv420p", "-c:a", "aac", "-shortest", src], check=True)
        d = sample_project()
        d["titles"] = [{"id": "t1", "name": "Show", "source": src,
                        "chapters": [0] + [f * 1001 / 30000 for f in CHAPTER_FRAMES]}]
        m = d["menus"][0]
        m.pop("background", None)
        m["background_color"] = "#203040"
        m["buttons"] = [{"id": "play", "label": "PLAY", "x": 120, "y": 220, "action": "title:t1"}]
        d["menus"] = [m]
        path = os.path.join(cls.dir, "project.oncemore.json")
        with open(path, "w") as f:
            json.dump(d, f)
        cls.project = build_project(d, path)
        cls.out = os.path.join(cls.dir, "dvd")
        build.build(cls.project, cls.out, report.Reporter(out=io.StringIO(), err=io.StringIO()),
                    fast=True, cache=False)
        cls.vts = os.path.join(cls.out, "VIDEO_TS")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_progressive_title_and_menu(self):
        for name in ("VTS_01_1.VOB", "VIDEO_TS.VOB"):
            vob = os.path.join(self.vts, name)
            if not os.path.exists(vob):
                vob = os.path.join(self.vts, "VTS_01_0.VOB")
            with self.subTest(vob=os.path.basename(vob)):
                seqs, pics = flags(video_es(vob))
                self.assertTrue(seqs and pics)
                self.assertEqual(set(seqs), {0})
                self.assertEqual(set(pics), {(1, 0, 1)})

    def test_chapters_start_on_their_key_frames(self):
        es = video_es(os.path.join(self.vts, "VTS_01_1.VOB"))
        keys = set(i_frames(es))
        starts = cell_start_ptm(os.path.join(self.vts, "VTS_01_0.IFO"),
                                os.path.join(self.vts, "VTS_01_1.VOB"))
        self.assertEqual(len(starts), 1 + len(CHAPTER_FRAMES))
        for f, ptm in zip(CHAPTER_FRAMES, starts[1:]):
            with self.subTest(frame=f):
                self.assertIn(f, keys)
                self.assertEqual(ptm, f * 3003)          # the cell starts on that very frame


if __name__ == "__main__":
    unittest.main()
