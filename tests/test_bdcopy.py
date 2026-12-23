"""A source's H.264 picture used as it is on a Blu-ray (transcode: false).

What may be copied (bluray.copy_compliance, the field coding read from the
sequence parameter set), the bitrate plan with a copied picture, and a disc
whose copied pictures decode to the source's frames, with their parameter
sets where a Blu-ray stream has them, read by libbluray.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from fractions import Fraction

from oncemore import bluray, tools

from .helpers import have, run_cli

try:
    from . import bluray_sim
    LIBBLURAY = bluray_sim.load_library()
except Exception:  # pragma: no cover
    LIBBLURAY = None


def ffmpeg_lists(kind):
    try:
        return subprocess.run([tools.find("ffmpeg"), "-hide_banner", f"-{kind}"],
                              capture_output=True, text=True).stdout.split()
    except Exception:
        return []


X264 = have("ffmpeg", "ffprobe") and "libx264" in ffmpeg_lists("encoders") and \
    {"h264_mp4toannexb", "filter_units", "dump_extra"} <= set(ffmpeg_lists("bsfs"))

GOOD = {"codec": "h264", "profile": "High", "level": 41, "pix_fmt": "yuv420p", "width": 1920,
        "height": 1080, "sar": Fraction(1), "fps": 24000 / 1001, "gop": 24,
        "video_bit_rate": 20_000_000, "fields": False}


class TestCompliance(unittest.TestCase):
    def test_film(self):
        self.assertEqual(bluray.copy_compliance(GOOD, (24000, 1001)), [])

    def test_refused(self):
        for change, fps, why in (
                ({"codec": "mpeg2video"}, (24000, 1001), "not H.264"),
                ({"profile": "Constrained Baseline"}, (24000, 1001), "not High or Main"),
                ({"level": 42}, (24000, 1001), "level is 4.2"),
                ({"width": 1280, "height": 720}, (24000, 1001), "not 1920x1080"),
                ({"sar": Fraction(4, 3)}, (24000, 1001), "square pixels"),
                ({"fps": 25.0}, (24000, 1001), "frame rate is 25.000"),
                ({"gop": 250}, (24000, 1001), "250 frames long"),
                ({"gop": None}, (24000, 1001), "key frames cannot be found"),
                ({"video_bit_rate": 45_000_000}, (24000, 1001), "45.0 Mbit/s"),
                # 29.97 is 1080i: whole frames only where the headers can say so (§478)
                ({"fps": 30000 / 1001, "gop": 30, "headers": "slice groups"}, (30000, 1001),
                 "headers cannot say so (slice groups)"),
                ({"fps": 30000 / 1001, "gop": 30, "fields": None}, (30000, 1001),
                 "headers cannot say so")):
            with self.subTest(why=why):
                reasons = bluray.copy_compliance(dict(GOOD, **change), fps)
                self.assertTrue(any(why in r for r in reasons), reasons)

    def test_1080i(self):
        info = dict(GOOD, fps=30000 / 1001, gop=30, fields=True)
        self.assertEqual(bluray.copy_compliance(info, (30000, 1001)), [])
        self.assertEqual(bluray.copy_compliance(dict(info, fps=25.0, gop=25), (25, 1)), [])
        self.assertEqual(bluray.copy_compliance(dict(info, fields=False), (30000, 1001)), [])


class TestPlan(unittest.TestCase):
    def test_copied_picture_keeps_its_rate(self):
        hour, cap = 3600, bluray.CAPACITY["BD25"]
        shared = bluray.plan([(hour, 640_000), (hour, 640_000)], cap)
        # the second title's own 30 Mbit/s leaves the first less room
        mixed = bluray.plan([(hour, 640_000), (hour, 640_000, 30_000_000)], cap)
        self.assertLess(mixed["max_bps"], shared["max_bps"])
        self.assertEqual(mixed["total_seconds"], hour)            # (only the encoded one)
        # only copied pictures: nothing to share out
        alone = bluray.plan([(hour, 640_000, 30_000_000)], cap)
        self.assertEqual(alone["max_bps"], bluray.MAX_VIDEO_BPS)
        self.assertGreater(alone["estimated_bytes"], hour * 30_000_000 / 8)
        with self.assertRaises(Exception):
            bluray.plan([(3 * hour, 640_000, 30_000_000)], cap)    # does not fit


def make(path, rate, x264, profile=("-profile:v", "high")):
    subprocess.run([tools.find("ffmpeg"), "-hide_banner", "-v", "error", "-y", "-f", "lavfi",
                    "-i", f"testsrc2=size=1920x1080:rate={rate}:duration=3", "-f", "lavfi",
                    "-i", "sine=d=3:r=48000", "-c:v", "libx264", "-preset", "veryfast",
                    *profile, "-level", "4.1", "-maxrate", "30M", "-bufsize", "30M",
                    "-x264-params", x264, "-pix_fmt", "yuv420p", "-c:a", "ac3", "-ac", "2",
                    path], check=True)


def frames(path):
    """A digest of every decoded picture of a file's video."""
    out = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-i", path, "-map", "0:v",
                          "-f", "framemd5", "-"], capture_output=True, text=True, check=True).stdout
    return [line.rsplit(",", 1)[1].strip() for line in out.splitlines()
            if line and not line.startswith("#")]


def nal_types(m2ts, count=12):
    """The first H.264 NAL unit types of a Blu-ray stream's video."""
    with open(m2ts, "rb") as f:
        data = f.read()
    es = bytearray()
    for i in range(0, len(data), 192):
        p = data[i + 4:i + 192]
        if ((p[1] & 0x1F) << 8 | p[2]) != bluray.VIDEO_PID:
            continue
        payload = p[4 + (1 + p[4] if p[3] & 0x20 else 0):]
        if p[1] & 0x40:                                   # a PES packet starts here
            payload = payload[9 + payload[8]:]
        es += payload
    out, at = [], 0
    while len(out) < count:
        at = es.find(b"\0\0\1", at)
        if at < 0:
            break
        out.append(es[at + 3] & 0x1F)
        at += 3
    return out


def broken_counters(m2ts):
    """The video's packets whose number does not follow the last one's."""
    with open(m2ts, "rb") as f:
        data = f.read()
    out, last = [], None
    for i in range(0, len(data), 192):
        if ((data[i + 5] & 0x1F) << 8 | data[i + 6]) == bluray.VIDEO_PID and data[i + 7] & 0x10:
            if last is not None and data[i + 7] & 15 != last + 1 & 15:
                out.append(i // 192)
            last = data[i + 7] & 15
    return out


def headers(m2ts):
    """Every header field of a file's video, as ffmpeg reads them: a list of
    (name, value), a picture's starting with its delimiter."""
    said = subprocess.run([tools.find("ffmpeg"), "-hide_banner", "-i", m2ts, "-map", "0:v", "-c", "copy",
                           "-bsf:v", "trace_headers", "-f", "null", "-"], capture_output=True, text=True).stderr
    out = []
    for line in said.splitlines():
        if "[trace_headers" in line or "[AVBSFContext" in line:
            words = line.split("] ", 1)[1].split()
            if words[:2] == ["Access", "Unit"]:
                out.append(("picture", 0))
            elif len(words) >= 5 and words[0].isdigit() and words[-2] == "=" and words[-1].lstrip("-").isdigit():
                out.append((words[1], int(words[-1])))
    return out


def broken_clock(m2ts, fps):
    """What is wrong with what a stream says of its reading (ITU-T H.264
    C.1): each picture must be in the buffer when it is decoded, and shown
    when its time stamp says."""
    sizes = subprocess.run([tools.find("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "packet=pts,dts,size", "-of", "csv=p=0", m2ts],
                           capture_output=True, text=True).stdout.split()
    packets = [[int(x) for x in line.split(",")[:3]] for line in sizes if line.strip(",")]
    pictures, sps = [], {}
    for name, value in headers(m2ts):
        if name == "picture":
            pictures.append({})
        elif pictures:
            pictures[-1].setdefault(name, value)
        sps.setdefault(name, value)
    out = []
    if len(pictures) != len(packets):
        return [f"{len(pictures)} pictures, {len(packets)} packets"]
    rate = (sps["bit_rate_value_minus1[0]"] + 1) << 6 + sps["bit_rate_scale"]
    buffer = (sps["cpb_size_value_minus1[0]"] + 1) << 4 + sps["cpb_size_scale"]
    tick = sps["num_units_in_tick"] / sps["time_scale"]
    if abs(1 / (2 * tick) - fps) > 0.001:
        out.append(f"the clock is {1 / (2 * tick):.3f} pictures a second")
    period = arrived = None
    for k, (p, (pts, dts, size)) in enumerate(zip(pictures, packets)):
        if p.get("pic_struct") != 0 or "cpb_removal_delay" not in p:
            out.append(f"picture {k} has no timing")
            continue
        now = 0 if period is None else period + p["cpb_removal_delay"] * tick
        if abs(now - k / fps) > 1e-6:
            out.append(f"picture {k} is decoded at {now:.4f}, not {k / fps:.4f}")
        if abs(p["dpb_output_delay"] * tick - (pts - dts) / 90000) > 0.002:
            out.append(f"picture {k} is shown {p['dpb_output_delay'] * tick:.4f} s later")
        if "initial_cpb_removal_delay[0]" in p:
            left = p["initial_cpb_removal_delay[0]"]
            total = left + p["initial_cpb_removal_delay_offset[0]"]
            if not 0 < left <= 90000 * buffer / rate:
                out.append(f"picture {k} waits {left}")
            if arrived is not None and left > 90000 * (now - arrived) + 1:
                out.append(f"picture {k} waits {left}, longer than it is there")
            period = now
        start = max(now - total / 90000, arrived if arrived is not None else -1e9)
        arrived = start + size * 8 / rate
        if arrived > now + 1e-6:
            out.append(f"picture {k} is {arrived - now:.4f} s late")
    return out


BD = "bluray-compat=1:slices=4:aud=1:nal-hrd=vbr:min-keyint=1:force-cfr=1"


@unittest.skipUnless(X264, "needs ffmpeg with libx264 and its H.264 bitstream filters")
class TestDisc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = d = tempfile.mkdtemp(prefix="oncemore-bdcopy-")
        make(os.path.join(d, "film.mp4"), "24000/1001", BD + ":keyint=24")
        make(os.path.join(d, "fields.mp4"), "30000/1001",
             BD + ":keyint=30:fake-interlaced=1:pic-struct=1")
        make(os.path.join(d, "frames.mp4"), "30000/1001", "keyint=30")
        with open(os.path.join(d, "project.oncemore.json"), "w") as f:
            json.dump({"version": 1,
                       "disc": {"label": "COPY", "standard": "NTSC", "aspect": "16:9",
                                "first_play": "title:film"},
                       "titles": [{"id": "film", "source": "film.mp4", "transcode": False,
                                   "chapters": [0, 1, 2]},
                                  {"id": "fields", "source": "fields.mp4", "transcode": False},
                                  {"id": "frames", "source": "frames.mp4", "transcode": False}]},
                      f)
        cls.out = os.path.join(d, "out")
        cls.rc, cls.stdout, cls.stderr = run_cli("build", d, "-o", cls.out, "--format", "bluray",
                                                 "--fast")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def stream(self, n):
        return os.path.join(self.out, "BDMV", "STREAM", f"{n:05d}.m2ts")

    def test_fields_read_from_the_stream(self):
        self.assertIs(bluray.coded_for_fields(os.path.join(self.tmp, "film.mp4")), False)
        self.assertIs(bluray.coded_for_fields(os.path.join(self.tmp, "fields.mp4")), True)
        self.assertIsNone(bluray.coded_for_fields(os.path.join(self.tmp, "nothing.mp4")))

    def test_copied(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)
        log = self.stdout + self.stderr
        self.assertIn("'film' in HD (3.0s, picture copied)", log)
        self.assertIn("'fields' in HD (3.0s, picture copied)", log)
        # the same pictures, decoded
        for n, name in ((1, "film"), (2, "fields"), (3, "frames")):
            self.assertEqual(frames(self.stream(n)), frames(os.path.join(self.tmp, name + ".mp4")))
        # a key picture: delimiter, parameter sets, then the SEI and slices
        for n in (1, 2, 3):
            types = nal_types(self.stream(n))
            self.assertEqual(types[:3], [9, 7, 8], types)
            self.assertLess(types.index(8), types.index(6))
            self.assertIn(5, types)

    def test_whole_frames_at_29_97_are_not_encoded_again(self):
        # (they were, until §478: a 29.97p file never went on a disc as it is)
        log = self.stdout + self.stderr
        self.assertNotIn("encoded for the Blu-ray anyway", log)
        self.assertIn("'frames' in HD (3.0s, picture copied)", log)
        path = self.stream(3)
        self.assertIs(bluray.coded_for_fields(path), True)
        self.assertEqual(broken_counters(path), [])
        self.assertEqual(broken_clock(path, 30000 / 1001), [])

    def test_a_film_has_its_clock_too(self):
        self.assertIs(bluray.coded_for_fields(self.stream(1)), False)
        self.assertEqual(broken_clock(self.stream(1), 24000 / 1001), [])

    @unittest.skipUnless(LIBBLURAY, "libbluray not installed")
    def test_read_by_libbluray(self):
        with bluray_sim.Disc(LIBBLURAY, self.out) as disc:
            self.assertTrue(disc.info()["bluray"])
            film = disc.playlist(1)
            # 1080p 23.976 (format 6, rate 1); chapters on the source's key frames
            self.assertEqual(film["video"], [(bluray.CODING_H264, 6, 1)])
            self.assertEqual(len(film["chapters"]), 3)
            for want, got in zip((0, 1, 2), film["chapters"]):
                self.assertLess(abs(got - want), 0.05)
            self.assertAlmostEqual(film["duration"], 3 + 8, delta=0.1)      # (8 s of black after it, §488)
            # 29.97: 1080i (format 4, rate 4)
            self.assertEqual(disc.playlist(2)["video"], [(bluray.CODING_H264, 4, 4)])
            self.assertEqual(disc.playlist(3)["video"], [(bluray.CODING_H264, 4, 4)])


if __name__ == "__main__":
    unittest.main()
