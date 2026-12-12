"""24-bit LPCM on a DVD (DECISIONS §222): a 24-bit source with lpcm_bits
auto or 24 is written at 24 bits, as the Blu-ray has done since §216.

ffmpeg's pcm_dvd makes packets of 168 samples at 24 bits (stereo), whatever
the filter before it gives, and the mpeg muxer stamps each PES with the PTS
of the first such packet starting in it. lpcmfix names the first 1/600 s
frame (80 samples) in the PES with its pointer, so it moves the PTS there
too. These tests check, on what oncemore makes: the IFO and the stream say
24 bits; every sample equals the source; each PES's PTS is the time of the
frame its pointer names; libdvdnav plays the title through; dvdauthor reads
the stream with no complaint about its audio times and writes the same
audio attributes as vtskit."""

import glob
import io
import os
import shutil
import struct
import subprocess
import unittest
from types import SimpleNamespace
from unittest import mock

from oncemore import encode, lpcmfix, report
from oncemore import build as B
from oncemore.errors import ProjectError

from .helpers import have
from .test_lpcm_216 import RATE, raw32, stream
from .test_media_basics import Media, ff

try:
    from . import dvdnav_sim
    LIBDVDNAV = dvdnav_sim.load_library()
except Exception:  # pragma: no cover
    LIBDVDNAV = None

FRAME_TICKS = 150            # 1/600 s at 90 kHz


def lpcm_packets(path):
    """Every LPCM PES of an MPEG-PS file: (substream, PTS or None, byte
    offset of its payload in the substream, payload bytes, frame count,
    first-access pointer, format byte)."""
    with open(path, "rb") as f:
        d = f.read()
    out, seen, i = [], {}, 0
    while (i := d.find(b"\x00\x00\x01\xbd", i)) >= 0:
        end = i + 6 + struct.unpack_from(">H", d, i + 4)[0]
        if d[i + 6] & 0xC0 != 0x80:
            i += 4
            continue
        pts = None
        if d[i + 7] & 0x80:
            p = d[i + 9:i + 14]
            pts = ((p[0] >> 1) & 7) << 30 | p[1] << 22 | (p[2] >> 1) << 15 | p[3] << 7 | p[4] >> 1
        sub = i + 9 + d[i + 8]
        if 0xA0 <= d[sub] <= 0xA7:
            sid, n = d[sub], end - (sub + 7)
            out.append((sid, pts, seen.get(sid, 0), n, d[sub + 1],
                        struct.unpack_from(">H", d, sub + 2)[0], d[sub + 5]))
            seen[sid] = seen.get(sid, 0) + n
        i = end
    return out


def disagreements(packets):
    """The packets whose PTS is not the time of the frame their pointer
    names (the first packet of a stream sets the stream's start)."""
    bad, start = [], {}
    for sid, pts, off, n, count, ptr, fmt in packets:
        fb = lpcmfix._frame_bytes(fmt)
        start.setdefault(sid, pts)
        if pts is None or not count:
            continue
        frame = (off + ptr - 4) // fb
        if (off + ptr - 4) % fb or pts != start[sid] + frame * FRAME_TICKS:
            bad.append((off, pts, start[sid] + frame * FRAME_TICKS))
    return bad


class TestPlan(unittest.TestCase):
    """What a DVD title is given (no ffmpeg)."""

    def title(self, **kw):
        return SimpleNamespace(**dict(dict(lpcm_bits="auto", dither=None, audio_gain=0.0,
                                           loudness=None, clips=[]), **kw))

    S24 = {"bits": 24, "sample_fmt": "s32", "rate": 48000, "channels": 2}
    S16 = {"bits": 16, "sample_fmt": "s16", "rate": 48000, "channels": 2}

    def test_plan(self):
        self.assertEqual(encode.lpcm_plan(self.title(), [self.S24], False), (24, None, True))
        self.assertEqual(encode.lpcm_plan(self.title(lpcm_bits=24), [self.S16], False),
                         (24, None, False))
        # (unchanged: a 16-bit source, or 16 asked for)
        self.assertEqual(encode.lpcm_plan(self.title(), [self.S16], False), (16, None, False))
        self.assertEqual(encode.lpcm_plan(self.title(lpcm_bits=16), [self.S24], False),
                         (16, "triangular", True))

    def test_commands(self):
        self.assertEqual(encode.audio_args("lpcm", 0, framing=False, bits=24),
                         ["-c:a", "pcm_dvd", "-sample_fmt", "s32", "-ar", "48000", "-ac", "2"])
        self.assertEqual(encode.audio_args("lpcm", 0, framing=False),
                         ["-c:a", "pcm_s16be", "-ar", "48000", "-ac", "2"])
        # (no 80-sample framing at 24 bits: pcm_dvd makes 168-sample packets)
        t = self.title(lpcm_depth=24, lpcm_dither=None)
        self.assertEqual(encode.lpcm_filter(t),
                         "aresample=48000,aformat=sample_fmts=s32:channel_layouts=stereo")
        t = self.title(lpcm_depth=16, lpcm_dither=None)
        self.assertEqual(encode.lpcm_filter(t), encode.LPCM_FRAME_FILTER)


def pes(sid, fmt, payload, pts):
    """A private stream 1 PES with a DVD LPCM header and a PTS."""
    p = bytes([0x21 | ((pts >> 29) & 0x0E), (pts >> 22) & 0xFF, ((pts >> 14) & 0xFE) | 1,
               (pts >> 7) & 0xFF, ((pts << 1) & 0xFE) | 1])
    body = bytes([sid, 7, 0, 4, 0x0C, fmt, 0x80]) + bytes(payload)
    return b"\x00\x00\x01\xbd" + struct.pack(">H", 3 + 5 + len(body)) + b"\x81\x80\x05" + p + body


class TestFix(unittest.TestCase):
    def test_24_bit_pts_moved_to_the_frame(self):
        # ffmpeg's layout: 2004 then 2010 bytes a PES, each stamped with the
        # first 168-sample (1008-byte) packet that starts in it
        sizes, off, buf = [2004] + [2010] * 9, 0, bytearray()
        for n in sizes:
            first_packet = -(-off // 1008) * 1008
            buf += pes(0xA0, 0x81, n, 90000 + first_packet // 6 * 90000 // 48000)
            off += n
        before = lpcm_packets_of(buf)
        self.assertTrue(disagreements(before))           # what ffmpeg wrote
        self.assertEqual(lpcmfix.fix_buffer(buf, {}), len(sizes))
        after = lpcm_packets_of(buf)
        self.assertEqual(disagreements(after), [])
        self.assertEqual(after[0][1], 90000)
        self.assertEqual(after[1][1:6], (90000 + 5 * FRAME_TICKS, 2004, 2010, 4, 400))
        # (a 16-bit stream's PTS are ffmpeg's, as in 1.6.12)
        buf = bytearray(pes(0xA0, 0x01, 2008, 90000) + pes(0xA0, 0x01, 2012, 91000))
        lpcmfix.fix_buffer(buf, {})
        self.assertEqual([p[1] for p in lpcm_packets_of(buf)], [90000, 91000])


def lpcm_packets_of(buf):
    path = os.path.join(TMP, "buf.mpg")
    with open(path, "wb") as f:
        f.write(buf)
    return lpcm_packets(path)


TMP = None


def setUpModule():
    global TMP
    import tempfile
    TMP = tempfile.mkdtemp(prefix="oncemore-lpcm24-")


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


class TestDvd24(Media):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        m = os.path.join(cls.dir, "media")
        # a 24-bit tone with something in the low 8 bits (-100 dBFS on top)
        a = "0.25*sin(2*PI*1000*t)+1e-5*sin(2*PI*330*t)"
        b = "0.25*sin(2*PI*997*t)+1e-5*sin(2*PI*440*t)"
        ff("-f", "lavfi", "-i", "color=gray:s=320x180:r=25:d=4", "-f", "lavfi",
           "-i", f"aevalsrc={a}|{b}:s=48000:d=4", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-c:a", "pcm_s24le", "-shortest", f"{m}/deep.mkv")

    def lpcm(self, **audio):
        return self.project({"source": "media/deep.mkv", "audio": dict(codec="lpcm", **audio)})

    def equal_to_source(self, out):
        src = raw32(os.path.join(self.dir, "media", "deep.mkv"))
        got = raw32(out)
        n = len(src) - 2 * RATE // 10
        self.assertGreater(len(got), n)
        self.assertTrue(any(v & 0xFF00 for v in src[:n]))      # (bits below 16 to keep)
        self.assertEqual(got[:n], src[:n])                     # every sample, all 24 bits

    def test_title(self):
        for audio in ({}, {"lpcm_bits": 24}):
            with self.subTest(**audio):
                p = self.lpcm(**audio)
                out = self.encode(p, "dvd")
                self.assertEqual((p.titles[0].lpcm_depth, p.titles[0].lpcm_dither), (24, None))
                self.assertEqual(stream(out)["codec_name"], "pcm_dvd")
                self.assertEqual(stream(out)["bits_per_raw_sample"], "24")
                self.assertTrue(disagreements(lpcm_packets(out)))   # (before lpcmfix)
                lpcmfix.fix_file(out)
                packets = lpcm_packets(out)
                self.assertEqual({p[6] for p in packets}, {0x81})    # 24-bit 48 kHz stereo
                self.assertEqual(disagreements(packets), [])
                self.equal_to_source(out)
        # (16 asked for: 16 bits, as in 1.6.12)
        p = self.lpcm(lpcm_bits=16)
        out = self.encode(p, "dvd")
        self.assertEqual(p.titles[0].lpcm_depth, 16)
        self.assertEqual(stream(out)["bits_per_raw_sample"], "16")

    def build(self, p):
        quiet = report.Reporter(out=io.StringIO(), err=io.StringIO())
        dvd = self.work()
        B.build(p, dvd, quiet, fast=True, cache=False)
        vob = os.path.join(dvd, "title.vob")
        with open(vob, "wb") as w:
            for part in sorted(glob.glob(os.path.join(dvd, "VIDEO_TS", "VTS_01_[1-9].VOB"))):
                with open(part, "rb") as r:
                    shutil.copyfileobj(r, w)
        return dvd, vob

    def test_disc(self):
        dvd, vob = self.build(self.lpcm())
        with open(os.path.join(dvd, "VIDEO_TS", "VTS_01_0.IFO"), "rb") as f:
            ifo = f.read()
        # (the title's first audio attributes, dvdinfo ifo.html: LPCM,
        # quantization 2 = 24 bits, 48 kHz, 2 channels)
        self.assertEqual(ifo[0x204] >> 5, 4)
        self.assertEqual(ifo[0x205], 0x81)
        self.assertEqual(stream(vob)["bits_per_raw_sample"], "24")
        packets = lpcm_packets(vob)
        self.assertEqual({p[6] for p in packets}, {0x81})
        self.assertEqual(disagreements(packets), [])
        self.equal_to_source(vob)

    @unittest.skipUnless(LIBDVDNAV, "needs libdvdnav")
    def test_plays(self):
        dvd, vob = self.build(self.lpcm())
        self.assertEqual({p[6] for p in lpcm_packets(vob)}, {0x81})     # (24 bits)
        with dvdnav_sim.DvdSim(dvd, LIBDVDNAV) as d:
            d.run_until(lambda e: e == dvdnav_sim.EV_NAV_PACKET and d.domain() == "title")
            self.assertEqual(d.audio_format(0), dvdnav_sim.AUDIO_LPCM)
            self.assertEqual(d.audio_channels(0), 2)
            blocks = [0]

            def done(e):
                if e == dvdnav_sim.EV_BLOCK_OK:
                    blocks[0] += 1
                return d.domain() != "title" or e == dvdnav_sim.EV_STOP
            try:
                d.run_until(done, 500_000)
            except dvdnav_sim.NavError:
                pass                                    # (stopped at the title's end)
        size = sum(os.path.getsize(f)
                   for f in glob.glob(os.path.join(dvd, "VIDEO_TS", "VTS_01_[1-9].VOB")))
        self.assertGreater(blocks[0], 0.9 * size / 2048)  # the whole title was read

    @unittest.skipUnless(have("dvdauthor"), "needs dvdauthor")
    def test_dvdauthor(self):
        """dvdauthor reads the title's audio times with no complaint (it
        derives each packet's from its frame count and warns when the PTS
        disagree: thousands of warnings before the PTS were moved) and
        writes the audio attributes vtskit writes."""
        p = self.lpcm()
        out = self.encode(p, "dvd")
        lpcmfix.fix_file(out)
        da = self.work()
        r = subprocess.run(["dvdauthor", "-o", da, "-t", out], capture_output=True, text=True,
                           env=dict(os.environ, VIDEO_FORMAT="PAL"))
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        log = r.stdout + r.stderr
        self.assertIn("24bps", log)
        self.assertNotIn("Audio pts", log)
        self.assertNotIn("Discontinuity", log)
        dvd, _ = self.build(self.lpcm())

        def audio(path):
            with open(os.path.join(path, "VIDEO_TS", "VTS_01_0.IFO"), "rb") as f:
                ifo = f.read()
            return ifo[0x202:0x204] + ifo[0x204:0x206]
        self.assertEqual(audio(dvd), audio(da))
        # (and dvdauthor took ffmpeg's stream before lpcmfix with thousands)
        raw = self.encode(self.lpcm(), "dvd")
        r = subprocess.run(["dvdauthor", "-o", self.work(), "-t", raw], capture_output=True,
                           text=True, env=dict(os.environ, VIDEO_FORMAT="PAL"))
        self.assertIn("Audio pts", r.stdout + r.stderr)


class TestRoom(Media):
    """24 bits from auto go to 16 on a DVD when the titles would not fit or
    the picture would have too little of the DVD's rate (§222)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ff("-f", "lavfi", "-i", "color=gray:s=320x180:r=25:d=2", "-f", "lavfi",
           "-i", "aevalsrc=0.1*sin(2*PI*1000*t)|0.1*sin(2*PI*1000*t):s=48000:d=2",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "pcm_s24le", "-shortest",
           os.path.join(cls.dir, "media", "deep.mkv"))

    def test_does_not_fit(self):
        real = encode.plan_bitrate

        def plan(items, *a, **k):
            if any(audio > 1_536_000 for _, audio, *_ in items):
                raise ProjectError("content does not fit", code="not_fit")
            return real(items, *a, **k)
        title = {"source": "media/deep.mkv", "audio": {"codec": "lpcm"}}
        p = self.project(title)
        with mock.patch.object(encode, "plan_bitrate", plan):
            _, out = B.inspect(p)
        t = p.titles[0]
        self.assertEqual((t.lpcm_depth, t.lpcm_dither), (16, "triangular"))
        w = [x for x in out["warnings"] if x.startswith("titles[0].audio: 24-bit LPCM")]
        self.assertEqual(len(w), 1, out["warnings"])
        self.assertEqual(out["warning_codes"][w[0]],
                         {"code": "lpcm_fit_16", "params": {"title": "t1"}})
        # asked for 24: not lowered, the error stands
        title["audio"]["lpcm_bits"] = 24
        with mock.patch.object(encode, "plan_bitrate", plan):
            with self.assertRaises(ProjectError):
                B.inspect(self.project(title))
        # (it fits: 24 bits, and the picture's peak leaves room for them)
        p = self.project({"source": "media/deep.mkv", "audio": {"codec": "lpcm"}})
        _, out = B.inspect(p)
        self.assertEqual(p.titles[0].lpcm_depth, 24)
        self.assertFalse([x for x in out["warnings"] if "16 bits" in x])
        self.assertEqual(encode.peak_bitrate(p.titles[0].audio_bps), 9_800_000 - 2_304_000)

    def test_rate(self):
        tracks = [{"source": "media/deep.mkv"}] * 4      # 4 x 2.304 Mbit/s
        p = self.project({"source": "media/deep.mkv", "audio": {"codec": "lpcm"},
                          "audio_tracks": tracks})
        _, out = B.inspect(p)
        self.assertEqual(p.titles[0].lpcm_depth, 16)
        w = [x for x in out["warnings"] if "16 bits" in x]
        self.assertEqual(len(w), 1, out["warnings"])
        self.assertEqual(out["warning_codes"][w[0]]["code"], "lpcm_rate_16")
        # three fit: 6.9 Mbit/s leaves the picture more than 1
        p = self.project({"source": "media/deep.mkv", "audio": {"codec": "lpcm"},
                          "audio_tracks": tracks[:3]})
        B.inspect(p)
        self.assertEqual(p.titles[0].lpcm_depth, 24)
        # asked for 24: an issue
        p = self.project({"source": "media/deep.mkv",
                          "audio": {"codec": "lpcm", "lpcm_bits": 24}, "audio_tracks": tracks})
        with self.assertRaises(ProjectError) as e:
            B.inspect(p)
        self.assertEqual([i.get("code") for i in e.exception.issues], ["lpcm_rate"])


if __name__ == "__main__":
    unittest.main()
