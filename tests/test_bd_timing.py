"""A Blu-ray stream's arrival times and fields (DECISIONS §195).

Every 192-byte packet of a .m2ts starts with its arrival time stamp (ATS, a
27 MHz count). They rise with the stream's clock: from one PCR to the next
the stamps move as far as the PCR does, and the packets arrive at most at
the 48 Mbit/s the clip information gives. The null packets of ffmpeg's
constant mux rate are not in the file; only its last aligned unit (32
packets) is filled up with some (§488).

A 1080 Blu-ray keeps the motion of a source with fields: 1080i (top or
bottom field first) and 59.94p / 50p sources become 1080i, top field first,
every field a moment of its own; a 29.97p source stays progressive frames
and film stays 23.976p, as before. Measured on a white bar that moves 8
pixels a field (59.94 a second)."""

import io
import json
import os
import shutil
import struct
import subprocess
import tempfile
import types
import unittest
from unittest import mock

from oncemore import bluray, encode
from oncemore.project import build_project

from .helpers import have, run_cli

try:
    from . import bluray_sim
    LIBBLURAY = bluray_sim.load_library()
except Exception:  # pragma: no cover
    LIBBLURAY = None

TS_RATE_BPS = 48_000_000


def packets(path):
    """[(ats, pid, pcr or None)] of a BDAV stream."""
    with open(path, "rb") as f:
        data = f.read()
    assert len(data) % 192 == 0, path
    out = []
    for o in range(0, len(data), 192):
        ats = struct.unpack_from(">I", data, o)[0] & 0x3FFFFFFF
        assert data[o + 4] == 0x47, (path, o)
        pid = (data[o + 5] & 0x1F) << 8 | data[o + 6]
        pcr = None
        if data[o + 7] & 0x20 and data[o + 8] >= 7 and data[o + 9] & 0x10:
            b = data[o + 10:o + 16]
            base = b[0] << 25 | b[1] << 17 | b[2] << 9 | b[3] << 1 | b[4] >> 7
            pcr = base * 300 + ((b[4] & 1) << 8 | b[5])
        out.append((ats, pid, pcr))
    return out


def arrival(pk):
    """The arrival times unwrapped (the stamp counts modulo 2^30), and the
    steps that went back."""
    times, back = [pk[0][0]], 0
    for (a, _, _), (b, _, _) in zip(pk, pk[1:]):
        step = (b - a) % (1 << 30)
        if step >= 1 << 29:
            back += 1
            step -= 1 << 30
        times.append(times[-1] + step)
    return times, back


def bar_source(rate):
    """lavfi: a white bar 24 pixels wide moving 480 pixels a second."""
    return (f"color=black:s=1920x1080:r={rate}:d=3[bg];color=white:s=24x1080:r={rate}:d=3[bar];"
            "[bg][bar]overlay=x=mod(t*480\\,1800):y=0,format=yuv420p")


def bar_positions(path, n=24):
    """Where the bar is in each field (x of its middle), in display order."""
    w, h = 1920, 540
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-map", "0:v:0", "-vf",
                          "separatefields,extractplanes=y", "-frames:v", str(n),
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    out = []
    for k in range(len(raw) // (w * h)):
        row = raw[k * w * h + (h // 2) * w:k * w * h + (h // 2 + 1) * w]
        cols = [x for x in range(w) if row[x] > 224]
        out.append(sum(cols) / len(cols) if cols else None)
    return out


def field_order(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=field_order,profile,level,r_frame_rate", "-of", "json", path],
                       capture_output=True, text=True, check=True)
    return json.loads(p.stdout)["streams"][0]


class TestDropNulls(unittest.TestCase):
    def test_null_packets_are_left_out(self):
        def pkt(pid, k):
            return struct.pack(">I", k) + bytes([0x47, pid >> 8, pid & 0xFF, 0x10]) + \
                bytes([k & 0xFF]) * 184
        stream = [pkt(0x1011, 1), pkt(0x1FFF, 2), pkt(0x1FFF, 3), pkt(0x1100, 4),
                  pkt(0x0000, 5), pkt(0x1FFF, 6), pkt(0x1011, 7)]
        for chunk in (192, 192 * 2, 1000, 192 * 100):
            out = io.BytesIO()
            bluray.drop_nulls(io.BytesIO(b"".join(stream)), out, chunk=chunk)
            self.assertEqual(out.getvalue(),
                             b"".join(stream[k] for k in (0, 3, 4, 6)), chunk)

    def test_mux_options(self):
        args = bluray.m2ts_args("/w/t.m2ts")
        self.assertEqual(args[args.index("-muxrate") + 1], str(TS_RATE_BPS))
        self.assertEqual(args[-1], "/w/t.m2ts")

    @unittest.skipUnless(have("ffmpeg"), "needs ffmpeg")
    def test_through_a_pipe(self):
        # ffmpeg writes to a pipe; the file gets what passed through
        tmp = tempfile.mkdtemp(prefix="oncemore-through-")
        try:
            out = os.path.join(tmp, "t.m2ts")
            encode.run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=1",
                               "-c:v", "libx264", "-preset", "ultrafast"] + bluray.m2ts_args(out),
                              1.0, os.path.join(tmp, "log"), through=bluray.drop_nulls)
            pk = packets(out)
            self.assertGreater(len(pk), 10)
            self.assertNotIn(0x1FFF, {p for _, p, _ in pk})
            self.assertEqual(sorted(os.listdir(tmp)), ["log", "t.m2ts"])
            # without named pipes (a file system without them): the same stream
            with mock.patch.object(encode.os, "mkfifo", side_effect=OSError("no pipes")):
                encode.run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=1",
                                   "-c:v", "libx264", "-preset", "ultrafast"] +
                                  bluray.m2ts_args(out + "2"),
                                  1.0, os.path.join(tmp, "log"), through=bluray.drop_nulls)
            self.assertEqual(sorted(os.listdir(tmp)), ["log", "t.m2ts", "t.m2ts2"])
            self.assertEqual([p for _, p, _ in packets(out + "2")], [p for _, p, _ in pk])
            # ffmpeg failing still ends the reader, and says why
            with self.assertRaises(Exception):
                encode.run_ffmpeg(["-i", os.path.join(tmp, "missing.mp4")] +
                                  bluray.m2ts_args(os.path.join(tmp, "u.m2ts")), 1.0,
                                  os.path.join(tmp, "log2"), through=bluray.drop_nulls)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def disc(standard="NTSC", video="1080"):
    return build_project({"version": 1, "disc": {"label": "T", "standard": standard, "aspect": "16:9",
                                                 "bluray": {"video": video}},
                          "titles": [{"id": "t", "source": "a.mp4"}]},
                         "/x/project.oncemore.json", check_files=False).disc


class TestPictureMode(unittest.TestCase):
    def test_modes(self):
        t = types.SimpleNamespace
        for standard in ("NTSC", "PAL"):
            hd, d720 = disc(standard), disc(standard, "720")
            self.assertEqual(bluray.picture_mode(t(video_mode="interlaced"), hd), "interlaced")
            self.assertEqual(bluray.picture_mode(t(video_mode="progressive"), hd), "progressive")
            self.assertEqual(bluray.picture_mode(t(video_mode="pulldown"), hd), "pulldown")
            self.assertEqual(bluray.picture_mode(t(video_mode="interlaced"), d720), "fields")
            self.assertEqual(bluray.picture_mode(t(video_mode="progressive"), d720), "fields")

    def test_fields_are_coded_as_fields(self):
        x264 = lambda args: args[args.index("-x264-params") + 1]       # noqa: E731
        hd = disc()
        laced = bluray.stream_video_args(hd.fps, 20_000_000, False, (), hd, fields=True)
        self.assertIn(":interlaced=1:tff=1:pic-struct=1", x264(laced))
        self.assertNotIn("fake-interlaced", x264(laced))
        # progressive frames in the 1080i stream, film, 720p: as before
        self.assertIn("fake-interlaced=1", x264(bluray.stream_video_args(hd.fps, 20_000_000,
                                                                         False, (), hd)))
        film = bluray.stream_video_args((24000, 1001), 20_000_000, False, (), hd, fields=True)
        self.assertNotIn("interlaced", x264(film))
        d720 = disc("NTSC", "720")
        self.assertNotIn("interlaced", x264(bluray.stream_video_args(d720.fps, 20_000_000, False,
                                                                     (), d720, fields=True)))


@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestBuild(unittest.TestCase):
    """An NTSC disc of a tff 1080i, a bff 1080i, a 59.94p, a 29.97p and a
    film source, with a menu; and a PAL disc of a 50p source."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-bdtime-")
        d = cls.d = os.path.join(cls.tmp, "ntsc")
        pal = os.path.join(cls.tmp, "pal")
        os.makedirs(d)
        os.makedirs(pal)
        ff = ["ffmpeg", "-v", "error", "-y"]
        sine = ["-f", "lavfi", "-i", "sine=duration=3"]
        h264 = ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest"]
        # (the field order comes from setfield; ffmpeg 7+ has no -top)
        laced = ["-c:v", "mpeg2video", "-b:v", "15M", "-flags", "+ilme+ildct", "-c:a", "mp2",
                 "-shortest"]
        p60 = bar_source("60000/1001")
        for name, args in (
                ("tff.mpg", ["-f", "lavfi", "-i", p60 + ",tinterlace=interleave_top,setfield=tff"]
                 + sine + laced),
                ("bff.mpg", ["-f", "lavfi", "-i", p60 + ",tinterlace=interleave_bottom,setfield=bff"]
                 + sine + laced),
                ("p60.mp4", ["-f", "lavfi", "-i", p60] + sine + h264),
                ("p30.mp4", ["-f", "lavfi", "-i", bar_source("30000/1001")] + sine + h264),
                ("film.mp4", ["-f", "lavfi", "-i", bar_source("24000/1001")] + sine + h264)):
            subprocess.run(ff + args + [os.path.join(d, name)], check=True)
        subprocess.run(ff + ["-f", "lavfi", "-i", bar_source("50")] + sine + h264 +
                       [os.path.join(pal, "p50.mp4")], check=True)
        titles = [{"id": n, "source": f, "end_action": f"title:{nxt}" if nxt else "stop"}
                  for n, f, nxt in (("tff", "tff.mpg", "bff"), ("bff", "bff.mpg", "p60"),
                                    ("p60", "p60.mp4", "p30"), ("p30", "p30.mp4", "film"),
                                    ("film", "film.mp4", None))]
        with open(os.path.join(d, "project.oncemore.json"), "w") as f:
            json.dump({"version": 1,
                       "disc": {"label": "BDTIME", "standard": "NTSC", "aspect": "16:9",
                                "first_play": "title:tff", "title_key": "menu:m"},
                       "menus": [{"id": "m", "buttons": [
                           {"id": "a", "label": "PLAY", "x": 100, "y": 200, "action": "title:tff"}]}],
                       "titles": titles}, f)
        with open(os.path.join(pal, "project.oncemore.json"), "w") as f:
            json.dump({"version": 1, "disc": {"label": "PAL", "standard": "PAL", "aspect": "16:9"},
                       "titles": [{"id": "p50", "source": "p50.mp4"}]}, f)
        cls.out, cls.pal = os.path.join(cls.tmp, "out"), os.path.join(cls.tmp, "out-pal")
        cls.runs = [run_cli("build", d, "-o", cls.out, "--format", "bluray", "--fast", "--json"),
                    run_cli("build", pal, "-o", cls.pal, "--format", "bluray", "--fast")]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        for rc, out, err in self.runs:
            self.assertEqual(rc, 0, err + out)

    def stream(self, n, out=None):
        return os.path.join(out or self.out, "BDMV", "STREAM", f"{n:05d}.m2ts")

    def streams(self):
        folder = os.path.join(self.out, "BDMV", "STREAM")
        return [os.path.join(folder, f) for f in sorted(os.listdir(folder))] + [self.stream(1, self.pal)]

    def test_arrival_times_follow_the_clock(self):
        paths = self.streams()
        # five titles, the menu, the black after the last (§488), the PAL title
        self.assertEqual(len(paths), 8)
        for path in paths:
            pk = packets(path)
            times, back = arrival(pk)
            self.assertEqual(back, 0, path)
            self.assertTrue(all(b > a for a, b in zip(times, times[1:])), path)
            pids = [pid for _, pid, _ in pk]
            filled = next(k for k, pid in enumerate(reversed(pids)) if pid != 0x1FFF)
            self.assertNotIn(0x1FFF, pids[:len(pids) - filled], path)
            self.assertLess(filled, 32, path)
            self.assertEqual(len(pids) % 32, 0, path)
            pcrs = [(times[k], p[2]) for k, p in enumerate(pk) if p[2] is not None]
            self.assertGreater(len(pcrs), 10, path)
            # the stamps move with the PCR (within 1 ms over the whole stream)
            t0, c0 = pcrs[0]
            drift = [abs((t - t0) - (c - c0)) for t, c in pcrs]
            self.assertLess(max(drift), 27_000, path)
            # and never faster than the 48 Mbit/s of the clip information, which is the transport
            # stream's: 188 bytes of each packet, without its stamp (the black of §488 fills it)
            span = (times[-1] - times[0]) / 27e6
            self.assertGreater(span, 0.5, path)
            for a in range(0, len(times) - 1, 997):
                b = min(len(times) - 1, a + 4000)
                rate = (b - a) * 188 * 8 / ((times[b] - times[a]) / 27e6)
                self.assertLessEqual(rate, TS_RATE_BPS * 1.001, path)

    def assertMoves(self, path, step):
        pos = bar_positions(path)
        steps = [round(b - a) for a, b in zip(pos, pos[1:]) if a is not None and b is not None]
        self.assertGreater(len(steps), 16, (path, pos))
        # (the first picture may be held once while the source's clock starts)
        self.assertEqual(steps[2:], [step] * len(steps[2:]), (path, pos))

    def test_fields_keep_their_motion(self):
        # titles 1-3: tff 1080i, bff 1080i, 59.94p: every field 8 pixels on
        for n in (1, 2, 3):
            v = field_order(self.stream(n))
            self.assertEqual((v["field_order"], v["r_frame_rate"]), ("tt", "30000/1001"), n)
            self.assertMoves(self.stream(n), 8)
        # PAL 50p: every field 1/50 s on (9.6 pixels, shown as 8 or 10)
        v = field_order(self.stream(1, self.pal))
        self.assertEqual((v["field_order"], v["r_frame_rate"]), ("tt", "25/1"))
        pos = bar_positions(self.stream(1, self.pal))
        steps = [round(b - a) for a, b in zip(pos, pos[1:])][2:]
        self.assertTrue(set(steps) <= {8, 10} and len(steps) > 16, pos)

    def test_progressive_and_film_stay_as_they_were(self):
        # 29.97p: both fields of a frame show the same moment (as before)
        v = field_order(self.stream(4))
        self.assertEqual((v["field_order"], v["r_frame_rate"]), ("progressive", "30000/1001"))
        pos = bar_positions(self.stream(4))
        steps = [round(b - a) for a, b in zip(pos, pos[1:])][2:]
        self.assertEqual(sorted(set(steps)), [0, 16], pos)
        self.assertTrue(all(0 in steps[k:k + 2] for k in range(len(steps) - 1)), pos)
        v = field_order(self.stream(5))
        self.assertEqual((v["field_order"], v["r_frame_rate"]), ("progressive", "24000/1001"))

    @unittest.skipUnless(LIBBLURAY, "libbluray not installed")
    def test_libbluray_plays_them(self):
        with bluray_sim.Disc(LIBBLURAY, self.out) as bd:
            self.assertTrue(bd.info()["bluray"])
            for n in (1, 2, 3, 4):
                self.assertEqual(bd.playlist(n)["video"], [(bluray.CODING_H264, 4, 4)], n)
            self.assertEqual(bd.playlist(5)["video"], [(bluray.CODING_H264, 6, 1)])
            events = [e for e in bd.play() if e[0] in ("title", "playlist", "end", "error")
                      and e != ("title", 0xFFFF)]
        self.assertNotIn("error", [e[0] for e in events])
        self.assertEqual([e for e in events if e[0] == "playlist"],
                         [("playlist", n) for n in (1, 2, 3, 4, 5)])
        self.assertEqual(events[-1], ("end", 0))


if __name__ == "__main__":
    unittest.main()
