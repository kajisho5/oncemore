"""Parity cases of step 8b (DECISIONS §420): oncemore.bluray and oncemore.burn
(tests/rust_parity_cli8b.py runs them for the Python package,
rust/src/parity8b.rs for the Rust port).

The programs are step 7a's world: their answers are the case's. The bytes
the code reads are made here: H.264 parameter sets and Annex B streams,
BDAV streams (.m2ts) with key frames and null packets, ISO 9660 and UDF
images, DVD-Video images large enough for a layer break (sparse)."""

import copy
import json
import os
import random

from tests import rust_parity_cases7a as c7a
from tests.rust_parity_cases7a import C, MINOR, _Worlds, _audio, _frac, _info, _rooted

VIDEOS = ["1080", "720", "1080", "720", "480"]
RATES = [[24000, 1001], [25, 1], [30000, 1001], [50, 1], [60000, 1001], [30, 1], [24, 1]]


# -- bytes --------------------------------------------------------------------------------

class _BitWriter:
    def __init__(self):
        self.bits = []

    def u(self, n, v):
        self.bits += [(v >> (n - 1 - k)) & 1 for k in range(n)]

    def ue(self, v):
        v += 1
        n = v.bit_length()
        self.bits += [0] * (n - 1)
        self.u(n, v)

    def se(self, v):
        self.ue(2 * v - 1 if v > 0 else -2 * v)

    def data(self):
        bits = self.bits + [1] + [0] * ((8 - (len(self.bits) + 1) % 8) % 8)
        return bytes(int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))


def _sps(rng):
    """An H.264 sequence parameter set (the NAL unit, its header byte included)."""
    b = _BitWriter()
    profile = rng.choice([100, 77, 66, 110, 122, 244, 118])
    b.u(8, profile)
    b.u(8, 0)
    b.u(8, rng.choice([40, 41, 42, 51]))
    b.ue(rng.choice([0, 1, 31]))
    if profile in (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135):
        chroma = rng.choice([1, 1, 3])
        b.ue(chroma)
        if chroma == 3:
            b.u(1, 0)
        b.ue(rng.choice([0, 2]))
        b.ue(rng.choice([0, 2]))
        b.u(1, 0)
        scaling = rng.random() < 0.4
        b.u(1, scaling)
        if scaling:
            for k in range(8):
                present = rng.random() < 0.5
                b.u(1, present)
                if present:
                    for _ in range(16 if k < 6 else 64):
                        b.se(rng.choice([0, 1, -1, 8, -8, 100]))
    b.ue(rng.choice([0, 4, 12]))
    poc = rng.choice([0, 1, 2])
    b.ue(poc)
    if poc == 0:
        b.ue(rng.choice([2, 4]))
    elif poc == 1:
        b.u(1, 1)
        b.se(rng.choice([0, -3, 5]))
        b.se(rng.choice([0, 2]))
        n = rng.choice([0, 1, 3])
        b.ue(n)
        for _ in range(n):
            b.se(rng.choice([1, -1, 7]))
    b.ue(rng.choice([1, 4]))
    b.u(1, 0)
    b.ue(rng.choice([119, 79, 44]))
    b.ue(rng.choice([67, 33, 44]))
    b.u(1, rng.choice([0, 1]))
    b.u(1, 1)
    body = b.data()
    # (emulation prevention: 00 00 0x becomes 00 00 03 0x)
    out, zeros = bytearray(), 0
    for x in body:
        if zeros >= 2 and x <= 3:
            out.append(3)
            zeros = 0
        out.append(x)
        zeros = zeros + 1 if x == 0 else 0
    return bytes([0x67]) + bytes(out)


def _annexb(rng):
    """ffmpeg's first picture as Annex B: parameter sets, slices; or noise."""
    roll = rng.random()
    if roll < 0.1:
        return bytes(rng.randrange(256) for _ in range(rng.choice([0, 5, 40])))
    parts = []
    if roll < 0.85:
        parts.append(_sps(rng))
    parts.append(bytes([0x68, 0xEE, 0x3C, 0x80]))
    parts += [bytes([0x06, 0x05, 0x01, 0x80])] * rng.choice([0, 1])
    parts += [bytes([0x65, 0x88, 0x84, rng.randrange(256)])] * rng.choice([0, 1, 4])
    parts += [bytes([0x41, 0x9A, 0x00])] * rng.choice([0, 2])
    if rng.random() < 0.2:
        parts.append(bytes([0x67, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]))
    out = b""
    for k, p in enumerate(parts):
        out += (b"\0\0\0\1" if k == 0 or rng.random() < 0.5 else b"\0\0\1") + p
    return out


def _pts(v):
    return bytes([0x21 | ((v >> 29) & 0x0E), (v >> 22) & 0xFF, ((v >> 14) & 0xFE) | 1, (v >> 7) & 0xFF,
                  ((v << 1) & 0xFE) | 1])


def _ts_packet(pid, pusi=False, rai=False, pcr=False, pts=None, cc=0):
    head = bytes([0x47, (0x40 if pusi else 0) | (pid >> 8), pid & 0xFF])
    body = b""
    if rai or pcr:
        af = bytes([(0x40 if rai else 0) | (0x10 if pcr else 0)]) + (b"\0" * 6 if pcr else b"")
        body += bytes([len(af)]) + af
        afc = 3
    else:
        afc = 1
    if pts is not None:
        body += b"\0\0\1\xE0\0\0\x80\x80\x05" + _pts(pts)
    pkt = head + bytes([(afc << 4) | (cc & 15)]) + body
    return pkt + b"\xFF" * (188 - len(pkt))


def _crc(data):
    c = 0xFFFFFFFF
    for b in data:
        c ^= b << 24
        for _ in range(8):
            c = (c << 1) ^ 0x04C11DB7 if c & 0x80000000 else c << 1
            c &= 0xFFFFFFFF
    return c


def _pmt(rng):
    """A program map table packet (PID 0x0100): the video, and audio, PG and
    IG streams or not."""
    streams = [(0x1B, 0x1011)] + rng.sample([(0x81, 0x1100), (0x81, 0x1101), (0x80, 0x1100), (0x90, 0x1200),
                                             (0x91, 0x1400)], rng.choice([0, 1, 2]))
    body = bytes([0, 1, 0xC1, 0, 0, 0xF0 | 0x10, 0x11, 0xF0, 0])
    for kind, pid in streams:
        body += bytes([kind, 0xE0 | pid >> 8, pid & 0xFF, 0xF0, 0])
    n = len(body) + 4
    section = bytes([2, 0xB0 | n >> 8, n & 0xFF]) + body
    section += _crc(section).to_bytes(4, "big")
    pkt = bytes([0x47, 0x41, 0x00, 0x10, 0]) + section
    return b"\0\0\0\0" + pkt + b"\xFF" * (188 - len(pkt))


def _m2ts(rng, pictures=None, broken=None):
    """A BDAV stream: a picture a packet (every n-th a key frame), filler and
    null packets between."""
    out = bytearray()
    n = pictures if pictures is not None else rng.choice([1, 3, 12])
    gop = rng.choice([1, 3, 6])
    step = rng.choice([3003, 3750, 1501])
    first = rng.choice([0, 90000, 2 ** 33 - 6006, 189000])
    if rng.random() < 0.85:
        out += _pmt(rng)
    for k in range(n):
        for _ in range(rng.choice([0, 1, 2])):
            out += b"\0\0\0\0" + _ts_packet(0x1FFF)
        if rng.random() < 0.2:
            out += b"\0\0\0\0" + _ts_packet(0x1100, pusi=True, pts=first + k * step)
        out += bytes([0, 0, k >> 8 & 0xFF, k & 0xFF]) + _ts_packet(
            0x1011, pusi=True, rai=k % gop == 0, pcr=k == 0, pts=first + ((k + 1) % n) * step if rng.random() < 0.2
            else first + k * step, cc=k)
        out += b"\0\0\0\0" + _ts_packet(0x1011, cc=k)
    if broken == "length":
        out += b"\0" * 5
    elif broken == "sync" and out:
        out[5] = 0x47
        out[4] = 0x00
    elif broken == "nokeys":
        out = bytearray(b"\0\0\0\0" + _ts_packet(0x1FFF))
    return bytes(out)


def _blob(data, at=0, size=None):
    return {"size": size if size is not None else at + len(data), "parts": [[at, data.hex()]]}


# -- bluray: what needs no computer --------------------------------------------------------

def _btitle(rng):
    t = c7a._title(rng, clips=rng.random() < 0.2)
    for k in ("buttons", "captions", "captions_offset"):
        t.pop(k, None)
    if rng.random() < 0.4:
        t["audio_tracks"] = [{"source": rng.choice([t["source"], "/m/snd.wav"]), "stream": rng.choice([0, 1]),
                              "lang": rng.choice([None, "en", "JA", "xx", "", "fr"]),
                              "default": rng.random() < 0.4} for _ in range(rng.randrange(1, 4))]
    if rng.random() < 0.3:
        t["dts_hd"] = [rng.choice([None, ["dtshd", 48000], ["dtshd_ma", 96000], ["dtshd_ma", 192000]])
                       for _ in range(rng.randrange(0, 3))]
    if rng.random() < 0.3:
        t["audio_peak_bps"] = rng.choice([0, 2_000_000, 6_000_000, 24_500_000, 3_000_000.5])
    if rng.random() < 0.2:
        t["bd_copy"] = True
    if rng.random() < 0.3:
        t["subtitles"] = [{"lang": rng.choice(["en", None, "de", "ZH"]), "default": rng.random() < 0.3,
                           "forced": rng.random() < 0.3} for _ in range(rng.randrange(1, 3))]
    if rng.random() < 0.2:
        t["slideshow"] = {"advance": rng.choice(["manual", "auto"])}
    if rng.random() < 0.3:
        t["chapters"] = rng.choice([[0, 10, 10.01, 20.5, 61.1], [5, 3, 0.04, -1, 7200], [0.0], [1001 / 30000, 0.5]])
    if rng.random() < 0.2:
        t["end_action"] = rng.choice(["menu:main", None, "next"])
    if rng.random() < 0.2:
        t["prohibit"] = ["fast_forward", "title"]
    return t


def _side(what):
    """Chances of their own for something added later, so that the cases that
    were there stay as they are."""
    return random.Random(repr(what))


def _bdisc(rng):
    d = {"standard": rng.choice(["NTSC", "PAL"]), "fps": rng.choice([[30000, 1001], [25, 1], [24000, 1001]]),
         "bluray_video": rng.choice(["1080", "720", "1080"])}
    if rng.random() < 0.5:
        d["bluray_quality"] = rng.choice([None, 16, 23, "21"])
    if rng.random() < 0.4:
        d["bluray_hardware"] = rng.random() < 0.7
    return d


def _hinfo(rng):
    """A probe of an H.264 picture, as copy_compliance and the hardware check read it."""
    i = {"codec": rng.choice(["h264", "h264", "h264", "hevc", None]),
         "profile": rng.choice(["High", "Main", "Baseline", None]),
         "width": rng.choice([1920, 1440, 1280, 720, 1920.0]), "height": rng.choice([1080, 720, 480]),
         "fps": rng.choice([_frac(24000, 1001), _frac(30000, 1001), _frac(25, 1), _frac(50, 1), _frac(60000, 1001),
                            29.97, None]),
         "gop": rng.choice([None, 0, 12, 24, 25, 30, 60, 24.0, 50]),
         "video_bit_rate": rng.choice([0, 8_000_000, 39_000_000, 41_000_000, None, 30_000_000.0])}
    for k, vals in (("level", [40, 41, 42, 51, 0]), ("pix_fmt", ["yuv420p", "yuv422p", "", None]),
                    ("rotation", [0, 90, None]), ("hdr", [None, "pq", "hlg"]),
                    ("sar", [_frac(1, 1), _frac(4, 3), None, 1, 1.333]), ("fields", [True, False, None, 1]),
                    ("bit_rate", [0, 45_000_000, 12_000_000, None])):
        if rng.random() < 0.6:
            i[k] = rng.choice(vals)
    if rng.random() < 0.4:
        i["audio"] = [{"bit_rate": rng.choice([192_000, None, 6_000_000, 0])} for _ in range(rng.randrange(0, 3))]
    if rng.random() < 0.05:
        i["level"] = None
    return i


def _bluray_call(rng):
    name = rng.choice(["frame_size", "bd_fps", "bd_format", "interlaced_format", "hd_frame", "plan", "plan", "plan",
                       "sps_frame_mbs_only", "sps_frame_mbs_only", "copy_compliance", "copy_compliance",
                       "audio_codec_args", "m2ts_args", "drop_nulls", "key_times", "picture_mode",
                       "stream_video_args", "video_args", "hardware_blocked", "hardware_video_args",
                       "hardware_problems", "hardware_problems", "audio_streams", "title_max_bps", "dts_hd",
                       "title_fps"])
    v, r, t, d = rng.choice(VIDEOS), rng.choice(RATES), _btitle(rng), _bdisc(rng)
    bps = rng.choice([40_000_000, 18_000_000, 25_000_000.5, 4_000_000])
    if name == "frame_size":
        return [name, v]
    if name in ("bd_fps", "bd_format", "interlaced_format"):
        return [name, r, v]
    if name == "hd_frame":
        return [name, d, rng.choice([None, r])]
    if name == "plan":
        items = []
        for _ in range(rng.choice([0, 1, 2, 4])):
            it = [rng.choice([0, 60, 3600.5, 7200, -5, 1800.25, 0.1]), rng.choice([192_000, 448_000, 1_536_000, 0, 6e6])]
            if rng.random() < 0.3:
                it.append(rng.choice([None, 0, 20_000_000, 35_000_000.5]))
            items.append(it)
        return [name, items, rng.choice([25_025_314_816, 50_050_629_632, 4_000_000_000, 1_000_000]),
                rng.choice([0, 0.0, 30, 600.5, 1e6]), rng.choice([0, 1_000_000, 30_000_000_000]),
                rng.choice([None, "BD50", ""]), rng.choice([None, None, 24_000_000, 0])]
    if name == "sps_frame_mbs_only":
        sps = _sps(rng) if rng.random() < 0.8 else bytes([0x67] + [rng.randrange(256) for _ in range(rng.choice([0, 3, 9]))])
        if rng.random() < 0.1:
            sps = bytes([0x67, 0x64, 0, 0x28, 0, 0, 0, 0, 0, 0])
        return [name, sps.hex()]
    if name == "copy_compliance":
        return [name, _hinfo(rng), r, v]
    if name == "audio_codec_args":
        return [name, t, rng.choice([0, 1, 2])]
    if name == "m2ts_args":
        return [name, rng.choice(["/w/t1.m2ts", "a b.m2ts"])]
    if name == "drop_nulls":
        data = _m2ts(rng)
        if rng.random() < 0.3:
            data += bytes(rng.randrange(256) for _ in range(rng.choice([1, 100, 191])))
        return [name, data.hex(), rng.choice([192, 192 * 3, 1000, 192 * 8192])]
    if name == "key_times":
        return [name, rng.choice([[], [0, 10, 10.01, 20.5], [5, 3, 0.04, 7200.7, 5.0], [0.001, 1e-9]]), r]
    if name == "picture_mode":
        return [name, t, d]
    if name == "stream_video_args":
        a = [name, r, bps, rng.random() < 0.3, rng.choice([[], [10.01, 20.0]]), v,
             rng.choice([None, 18, "22", 0]), rng.random() < 0.5]
        return a + [_side(a).random() < 0.3]
    if name in ("video_args", "hardware_video_args"):
        return [name, t, d, bps] + ([rng.random() < 0.3] if name == "video_args" else [])
    if name == "hardware_problems":
        return [name, _hinfo(rng), rng.choice([None, 0, 24, 31, 60, 24.5]), bps, r, v]
    if name == "title_max_bps":
        return [name, t, bps]
    if name == "dts_hd":
        return [name, t, rng.choice([0, 1, 3])]
    return [name, t, d]


def bluray_cases(rng, folder=None):
    out = []
    for _ in range(900):
        out.append(C("bluray.calls", MINOR, [_bluray_call(rng)]))
    out += _bluray_world_cases(rng, folder)
    out += _bluray_project_cases(rng, folder)
    return out


# -- bluray: the programs it runs -----------------------------------------------------------

PROBE_PICTURES = ['{"streams": [{"nb_read_packets": "1234"}]}', "1234\n1234\n", "", " 77 \n", "x\n", "12a\n",
                  "\u0661\u0662\n"]


def _bluray_world_cases(rng, folder):
    W = _Worlds(folder, "bluray")
    out = []

    def B(name, answers, files, *args, **kw):
        w = W(answers, **kw)
        out.append(C("bluray.world", w, files, name, *args))
        return w
    for _ in range(60):
        a = rng.choice([{"out_hex": _annexb(rng).hex()}, {"out_hex": _annexb(rng).hex()}, {"timeout": True},
                        {"missing": True}, {"rc": 1, "out_hex": ""}])
        B(rng.choice(["coded_for_fields", "idr_slices"]), [a], {}, rng.choice(["/m/a.mp4", "/m/b c.mkv"]),
          which=rng.choice([{"ffmpeg": "/usr/bin/ffmpeg"}, {"ffmpeg": "/usr/bin/ffmpeg"}, {}]))
    for _ in range(30):
        B("picture_count", [{"out": rng.choice(PROBE_PICTURES), "err": rng.choice(["", "bad file\n" * 40,
                                                                                    " moov atom not found "])}],
          {}, "/w/t1.m2ts", which=rng.choice([{"ffprobe": "/usr/bin/ffprobe"}, {"ffprobe": "/usr/bin/ffprobe"}, {}]))
    for _ in range(30):
        B("hardware_for", [rng.choice([{"out": c7a.ENCODERS}, {"out": ""}, {"rc": 1}])], {}, _btitle(rng),
          _bdisc(rng))
    for _ in range(60):
        given = rng.random() < 0.5
        probe = _hinfo(rng) if given else None
        disc = _bdisc(rng)
        if given and rng.random() < 0.5:
            # (one the check passes, or nearly)
            probe.update({"codec": "h264", "profile": rng.choice(["High", "High", "Main"]), "level": 41,
                          "width": 1920 if disc["bluray_video"] == "1080" else 1280,
                          "height": 1080 if disc["bluray_video"] == "1080" else 720, "pix_fmt": "yuv420p",
                          "sar": _frac(1, 1), "fps": _frac(*disc["fps"]) if rng.random() < 0.8 else _frac(25, 1),
                          "video_bit_rate": rng.choice([8_000_000, 30_000_000])})
        gop, slices = rng.choice([None, None, 12, 0, 70]), rng.choice([None, None, 4, 1])
        gops = [rng.choice([{"out": "K_\n__\n_\nK_\n" * rng.choice([1, 20])}, {"out": ""}, {"timeout": True}])]
        if given:
            # (the picture read back is bytes; the runs before it are text)
            answers = (gops if gop is None else []) + [{"out_hex": _annexb(rng).hex()}]
        else:
            # (the probe may run a second ffprobe for HDR: text answers only)
            answers = [rng.choice([{"out": c7a._ffprobe_json(rng)}, {"rc": 1, "err": "bad"}])] + gops * 3
        B("check_hardware_output", answers, {}, _btitle(rng), "/w/t1.m2ts", disc,
          rng.choice([40_000_000, 18_000_000]), probe, gop, slices)
    for k in range(110):
        answers = []
        for _ in range(rng.randrange(2, 10)):
            answers.append(rng.choice([{}, {"rc": 1, "err": "Error opening input file /m/a.mp4.\n"},
                                       {"out": c7a._progress_out(rng)}, {"err": c7a._loud_err(rng)},
                                       {"out": c7a.FILTERS}, {"out": c7a.ENCODERS}, {"write": "VIDEO" * rng.choice([1, 77])},
                                       {"write": "", "out": c7a._progress_out(rng)}, {"missing": True}
                                       if rng.random() < 0.1 else {}]))
        if rng.random() < 0.5:
            answers = [{"write": "M2TS" * rng.choice([1, 48, 96]), "out": c7a._progress_out(rng),
                        "err": c7a.LOUD} for _ in range(10)]
        w = W(answers)
        root = w["root"]
        t = _btitle(rng)
        info = _info(rng, video=rng.random() < 0.92)
        if info["duration"] is None and rng.random() < 0.8:
            info["duration"] = 42.0
        if rng.random() < 0.15:
            info["still"] = rng.choice(["/m/p.jpg", "/m/q.gif"])
        if rng.random() < 0.05:
            del info["duration"]
        probes = None
        if t.get("clips") or rng.random() < 0.3:
            probes = {s: _info(rng) for s in ("/m/a.mp4", "/m/b.mov", "/m/p.jpg", "/m/q.gif", "/m/snd.wav")}
        args = [t, info, _bdisc(rng), rng.choice([40_000_000, 18_000_000, 6_500_000.0]), f"{root}/out/t1.m2ts",
                f"{root}/work", rng.random() < 0.5, rng.random() < 0.5, probes,
                rng.choice([[], [], ["/w/s1.sup"], ["/w/s1.sup", "/w/s2.sup"]]),
                rng.choice([None, None, "/w/popup.sup", ""]), rng.choice([None, None, 300, 0])]
        files = {"out": None, "work": None} if rng.random() < 0.85 else {"work": None}
        out.append(C("bluray.world", w, files, "encode_title", *args))
    for k in range(40):
        answers = [rng.choice([{"write": "TRANSITION" * rng.choice([1, 50]), "out": c7a._progress_out(rng)},
                               {"write": "T"}, {"write": "TT", "out": "out_time_us=100000\n"},
                               {"rc": 1, "err": "Conversion failed!\n"}, {"missing": True}, {}])]
        answers *= 2  # (an HDR source asks ffmpeg for its filters first)
        w = W(answers)
        root = w["root"]
        info = _info(rng, video=True)
        info["duration"] = rng.choice([61.5, 3.0, 0.4, 7200.0, None if rng.random() < 0.2 else 5.0])
        out.append(C("bluray.world", w, {"out": None, "work": None}, "encode_transition",
                     rng.choice(["/m/fx.mp4", "/m/a b.mov"]), info, _bdisc(rng),
                     rng.choice([40_000_000, 12_000_000]), f"{root}/out/tr1.m2ts", f"{root}/work",
                     rng.random() < 0.5, rng.random() < 0.5))
    side = _side("the black after a title")
    for k in range(40):
        w = W([side.choice([{"write": ""}, {"write": "xx"}, {"rc": 1, "err": "Conversion failed!\n"}, {}])] * 2)
        root, disc = w["root"], _bdisc(side)
        if side.random() < 0.6:
            disc["bluray_end_black"] = side.choice([1, 5, 12])
        out.append(C("bluray.world", w, {"out": None, "work": None}, "encode_black",
                     side.choice([disc["fps"], [24000, 1001]]), side.randrange(0, 4), disc, f"{root}/out/black1.m2ts",
                     f"{root}/work", side.choice([None, None, 21_000_000, 40_000_000, 100_000]), None, side.random() < 0.5))
    for c in out:
        _rooted(c)
    return out


# -- bluray: the project as a Program --------------------------------------------------------

def _projects():
    from tests import rust_parity_cases as rc
    out = [(rc.BLURAY, rc._facts()), (rc.RICH, rc._facts()), (rc.ANGLED, rc._facts()), (rc.SMALL, rc._facts()),
           (rc.TIGHT, rc._facts()), (rc.BLURAY, rc._facts(fmt="bluray"))]
    for entry in rc._corpus()[:60]:
        out.append((entry["data"], dict(entry["facts"], float_sum=rc.FLOAT_SUM)))
    v = copy.deepcopy(rc.BLURAY)
    v["disc"]["bluray"]["video"] = "720"
    v["disc"]["standard"] = "PAL"
    out.append((v, rc._facts()))
    return out


def _extras(rng, data):
    ex = {}
    for t in data.get("titles", []) if isinstance(data.get("titles"), list) else []:
        if not isinstance(t, dict) or not isinstance(t.get("id"), str) or rng.random() < 0.4:
            continue
        e = {}
        if rng.random() < 0.4:
            e["video_mode"] = rng.choice(["pulldown", "interlaced", "progressive", None])
        if rng.random() < 0.4:
            e["dts_hd"] = [rng.choice([None, ["dtshd_ma", 96000], ["dtshd", 48000]])]
        if rng.random() < 0.3:
            e["lpcm_depth"] = rng.choice([16, 24])
        ex[t["id"]] = e
    return ex


def _bparts(rng, data):
    titles = [t["id"] for t in data.get("titles", []) if isinstance(t, dict) and isinstance(t.get("id"), str)] \
        if isinstance(data.get("titles"), list) else []
    menus = [m["id"] for m in data.get("menus", []) if isinstance(m, dict) and isinstance(m.get("id"), str)] \
        if isinstance(data.get("menus"), list) else []
    parts = {}
    if rng.random() < 0.7:
        parts["clips"] = {t: f"/w/{t}.m2ts" for t in titles if rng.random() < 0.8}
    if rng.random() < 0.6:
        parts["menus"] = {m: rng.choice([{"m2ts": f"/w/{m}.m2ts", "still": rng.random() < 0.5,
                                          "still_time": rng.choice([None, 5]), "loop_point": rng.choice([None, 2.5, 3]),
                                          "audio": rng.random() < 0.5}, {}]) for m in menus}
    if rng.random() < 0.3 and titles:
        parts["popups"] = [rng.choice(titles)]
    if rng.random() < 0.3:
        parts["transitions"] = {"/m/fx.mp4": "/w/fx.m2ts"}
    if rng.random() < 0.3 and titles:
        parts["angles"] = {titles[0]: rng.choice([[], ["/w/a2.m2ts"], ["/w/a2.m2ts", "/w/a3.m2ts"]])}
    side = _side([data, parts])
    if side.random() < 0.4:
        parts["tails"] = {t: "/w/black1.m2ts" for t in titles if side.random() < 0.7}
    return parts


def _piece(rng, key):
    marks = sorted(rng.sample(range(0, 450000, 9000), rng.choice([1, 2, 4])))
    p = {"clip": rng.choice(["00001", "00002", "00010"]), "video_format": 6, "frame_rate": 1,
         "audio": [[0x81, 2, "eng", 48000]] * rng.choice([0, 1, 2]), "pg": rng.choice([[], ["jpn"]]),
         "marks": marks, "end": marks[-1] + rng.choice([9000, 1])}
    for k, vals in (("ig", [True, False]), ("hold", [True, False, False]), ("still", [0, 2, [1, 5]]),
                    ("uo", [0, 3]), ("angles", [[], ["00011"]])):
        if rng.random() < 0.4:
            p[k] = rng.choice(vals)
    return p


def _bluray_project_cases(rng, folder):
    out = []
    projects = _projects()
    for data, facts in projects:
        for _ in range(3):
            out.append(C("bluray.program", data, facts, _extras(rng, data), _bparts(rng, data)))
        out.append(C("bluray.no_angles", data, facts, {}))
        out.append(C("bluray.nav", data, facts, _extras(rng, data), "disc_titles"))
        side = _side(data)
        for _ in range(2):
            of = json.loads(json.dumps(data))
            if side.random() < 0.6 and isinstance(of.get("disc"), dict) and isinstance(of["disc"].get("bluray", {}), dict):
                of["disc"].setdefault("bluray", {})["end_black"] = side.choice([0, 1, 12])
            out.append(C("bluray.nav", of, facts, _extras(side, data), "black", side.choice([None, 21_000_000, 90_000])))
        menus = [m["id"] for m in data.get("menus", []) if isinstance(m, dict)] \
            if isinstance(data.get("menus"), list) else []
        out.append(C("bluray.nav", data, facts, {}, "navigation",
                     rng.choice([None, {m: [rng.random() < 0.5, rng.choice([0, 1])] for m in menus if isinstance(m, str)}])))
        titles = [t["id"] for t in data.get("titles", []) if isinstance(t, dict) and isinstance(t.get("id"), str)] \
            if isinstance(data.get("titles"), list) else []
        pls = [p["id"] for p in data.get("playlists", []) if isinstance(p, dict)] \
            if isinstance(data.get("playlists"), list) else []
        for _ in range(3):
            kind = rng.choice(["title", "playlist", "menu", "transition", "playall"])
            ident = {"title": rng.choice(titles + ["nope"]) if titles else "x",
                     "playlist": rng.choice(pls + ["nope"]) if pls else "nope",
                     "menu": rng.choice(menus + ["nope"]) if menus else "m", "transition": rng.choice([1, 2, 0]),
                     "playall": None}[kind]
            keys = titles + [f"menu:{m}" for m in menus if isinstance(m, str)] + ["/m/fx.mp4"]
            pieces = {k: _piece(rng, k) for k in keys if rng.random() < 0.9}
            out.append(C("bluray.nav", data, facts, {}, "playlist_items", kind, ident, pieces))
    # the BDMV folder written of real (made up) clips
    base = os.path.join(folder or "/tmp", "bluray-bdmv")
    for k in range(30):
        data, facts = rng.choice(projects[:6] + projects[-1:])
        titles = [t["id"] for t in data["titles"]]
        menus = [m["id"] for m in data.get("menus", [])]
        blobs, parts = {}, {"clips": {}}
        for t in titles:
            roll = rng.random()
            if roll < 0.9:
                blobs[f"clips/{t}.m2ts"] = _blob(_m2ts(rng, broken=rng.choice([None] * 12 + ["length", "nokeys"])))
            parts["clips"][t] = f"clips/{t}.m2ts" if roll < 0.97 else f"clips/missing-{t}.m2ts"
        if menus and rng.random() < 0.6:
            parts["menus"] = {}
            for m in menus:
                blobs[f"clips/m-{m}.m2ts"] = _blob(_m2ts(rng))
                parts["menus"][m] = {"m2ts": f"clips/m-{m}.m2ts", "still": rng.random() < 0.5, "audio": False}
        side = _side([k, titles])
        if side.random() < 0.6:
            blobs["clips/black.m2ts"] = _blob(_m2ts(side))
            parts["tails"] = {t: "clips/black.m2ts" for t in titles if side.random() < 0.8}
        out.append(C("bluray.write_bdmv", os.path.join(base, f"case-{k}"), blobs, data, facts, _extras(rng, data),
                     parts, rng.choice(["out", "deep/out"])))
    base = os.path.join(folder or "/tmp", "bluray-scan")
    for k in range(40):
        data = _m2ts(rng, broken=rng.choice([None, None, None, "length", "sync", "nokeys"]))
        out.append(C("bluray.scan_m2ts", os.path.join(base, f"case-{k}"), {"c.m2ts": _blob(data)},
                     rng.choice(["c.m2ts", "c.m2ts", "missing.m2ts"]), rng.choice([0x1011, 0x1011, 0x1100])))
    return out


# -- burn -----------------------------------------------------------------------------------

HDIUTIL_LISTS = ["", "IOService:/ACPI/SATA@1/PRT0\n\tVendor: PIONEER\n\tProduct: DVD-RW DVR-XD11\n",
                 "/dev/disk3\n   vendor: ASUS\n   PRODUCT: SDRW-08D2S-U\n   Revision: 1.00\n\n/dev/disk4\n  x\n",
                 "  orphan: line\nDEV1\n\tVendor: \n\tProduct: P\n\tProduct: Q:R\n", "a\r\n\tvendor:v\r\nb\n",
                 "\u3000x\nY\n\u2028Vendor: A\n",
                 "PIONEER BD-RW   BDR-UD03 via USB (DRDeviceSupportLevelUnsupported)\n"
                 "\tIOService:/AppleARMPE/usb@1/IOBDServices\n",
                 "A B via USB (X)\nIOService:/a/b\nC  D via SATA (Y)\n  IODeviceTree:/c\n", "E via USB (Z)\n",
                 "IOService:/a\nIOService:/b\n", "F via G via USB (Z)\n\tVendor: H\n"]
BURN_LINES = ["  1234/5678 ( 26.3%) @2.4x, remaining 5:12 RBU 100.0% UBU  99.8%", "PERCENT:45.5",
              "PERCENT: -1", "PERCENT:12", "1234% done", "12.5%", "(100%)", "x 99.99 % y 50%", "1.5.5%",
              "9/0 (12%)", "5/4 (3.5%) @ 8x", "4/5(3%)@x", "UBU 101% RBU 50.5%", "RBU 10%RBU 20%", "aRBU 5%",
              "\u0661\u0662% done", "PERCENT:\u0665", "7/9 ( 1234%)", "  0/4700000000 ( 0.0%) @0.0x", "", "no numbers",
              "Writing: 33%", "x.5%", "100.0001%", "PERCENT:1e5", "12/34 ( 5.%)", "12/34 (5%) @1.x", "1/2 (3%) @12.5x"]
FAIL_TEXTS = ["No device found", "hdiutil: burn: no CD/DVD drives present", "could not find a burner", "unable to find any recorder", "no media present",
              "Disc is not blank", "not writeable", "media is read-only", "write-protected", "not enough space",
              "image exceeds the disc capacity", "exceeds capacity", "too large", "Verification failed",
              "verifying", "device busy", "drive in use", "something else", "", "NO DRIVES", "nobusy",
              "the bees are busy", "Unwritable", "not writable here", "\u0130 no disc"]


def _burn_call(rng):
    name = rng.choice(["check_speed", "parse_hdiutil_list", "mac_device", "failure_hint", "progress_of", "progress_of",
                       "detail_of", "detail_of", "verifies"])
    if name == "check_speed":
        return [name, rng.choice([None, "", "max", " MAX ", "4", "4x", " 8X ", "0", "-2", "1", 16, 0, 2.5, "x",
                                  "1_6", "\u0664", "+3", True, "ma x", "24xx"])]
    if name == "parse_hdiutil_list":
        return [name, rng.choice(HDIUTIL_LISTS)]
    if name == "mac_device":
        found = [{"device": d, "name": n} for d, n in (("IOService:/a", "A (USB)"), ("B via USB (X)", "B (USB)"),
                                                       ("/dev/disk4", "C"))][:rng.randrange(4)]
        return [name, rng.choice([None, "", "IOService:/a", "A (USB)", "B (USB)", "C", "D", "/x"]), found]
    if name == "failure_hint":
        return [name, rng.choice(FAIL_TEXTS), rng.choice([None, "", "/w/burn.log"])]
    if name in ("progress_of", "detail_of"):
        return [name, rng.choice(BURN_LINES)]
    return [name, rng.choice([["hdiutil", "burn", "/x.iso"], ["/usr/bin/hdiutil", "burn", "a", "-noverifyburn"],
                              ["hdiutil", "burn", "-testburn"], ["growisofs", "-Z", "/dev/sr0=/x.iso"], ["hdiutil"],
                              ["hdiutil", "info"]])]


def _iso_pvd(names, dirs=True):
    """An ISO 9660 image whose root directory holds `names`."""
    S = 2048
    pvd = bytearray(S)
    pvd[0:6] = b"\x01CD001"
    root = bytearray(34)
    root[0] = 34
    root[2:6] = (20).to_bytes(4, "little")
    root[6:10] = (20).to_bytes(4, "big")
    root[10:14] = S.to_bytes(4, "little")
    root[14:18] = S.to_bytes(4, "big")
    root[25] = 2
    pvd[156:190] = root
    d = bytearray(S)
    i = 0
    for n in [b"\0", b"\1"] + [x.encode() for x in names]:
        rec = bytearray(33 + len(n) + (len(n) + 1) % 2)
        rec[0] = len(rec)
        rec[2:6] = (21).to_bytes(4, "little")
        rec[6:10] = (21).to_bytes(4, "big")
        rec[25] = 2 if dirs else 0
        rec[32] = len(n)
        rec[33:33 + len(n)] = n
        d[i:i + len(rec)] = rec
        i += len(rec)
    return {"size": 22 * S, "parts": [[16 * S, bytes(pvd).hex()], [20 * S, bytes(d).hex()]]}


def _udf(rev, tag=6, domain=b"*OSTA UDF Compliant"):
    S = 2048
    avdp = bytearray(S)
    avdp[0:2] = (2).to_bytes(2, "little")
    avdp[16:20] = (4 * S).to_bytes(4, "little")
    avdp[20:24] = (32).to_bytes(4, "little")
    parts = [[256 * S, bytes(avdp).hex()]]
    for k, t in enumerate([1, tag, 8]):
        d = bytearray(S)
        d[0:2] = t.to_bytes(2, "little")
        if t == 6:
            d[217:217 + len(domain)] = domain
            d[240:242] = rev.to_bytes(2, "little")
        parts.append([(32 + k) * S, bytes(d).hex()])
    return {"size": 260 * S, "parts": parts}


def _images(rng):
    """{name: blob} of disc images the burn cases read."""
    from tests import rust_parity_cases as rc
    S = 2048
    imgs = {"dvd.iso": _iso_pvd(["VIDEO_TS", "AUDIO_TS"]), "bd.iso": _iso_pvd(["BDMV", "CERTIFICATE"]),
            "plain.iso": _iso_pvd(["DATA"]), "files.iso": _iso_pvd(["VIDEO_TS"], dirs=False),
            "udf250.iso": _udf(0x0250), "udf102.iso": _udf(0x0102), "udf0.iso": _udf(0), "udf260.iso": _udf(0x0260),
            "udfbad.iso": _udf(0x0250, domain=b"*OSTA UDF"), "udf_t8.iso": _udf(0x0250, tag=9),
            "tiny.iso": {"size": 100}, "empty.iso": {"size": 0},
            "big_dvd.iso": {"size": 5_000_000_000, "parts": _iso_pvd(["VIDEO_TS"])["parts"]},
            "huge.iso": {"size": 9_000_000_000}, "bd30.iso": {"size": 30_000_000_000,
                                                              "parts": _udf(0x0250)["parts"]},
            "bd60.iso": {"size": 60_000_000_000, "parts": _udf(0x0250)["parts"]}}
    # DVD-Video images (the layer break's): small ones and a dual-layer size
    ifos = rc._ifos(rng)
    for k in range(3):
        img = rc._iso_image(rng, ifos, damage=k == 2)
        if isinstance(img, (bytes, bytearray)):
            imgs[f"video{k}.iso"] = _blob(bytes(img), size=max(len(img), (2_400_000 if k == 0 else 0) * S))
    # dual-layer DVD-Video images: the files of VIDEO_TS moved far up (their
    # sectors in the folder's records), so that a chapter is in the middle
    from oncemore import layerbreak
    img = rc._iso_image(rng, ifos)
    found = layerbreak.chapters({n: d for n, d in ifos.items() if n == "VIDEO_TS.IFO" or n.endswith("_0.IFO")})
    for k in range(6):
        up = 1_200_000 + rng.randrange(16)
        if found and k % 3:
            # (a chapter on an ECC block: the break can go there)
            up = 1_200_000 + (-(20 + rng.choice(found)[3])) % 16
        vts = bytearray(img[19 * S:20 * S])
        files, i = [], 0
        while i < S and vts[i]:
            n = vts[i]
            if vts[i + 32] == 1 and vts[i + 33] > 1:
                lba = int.from_bytes(vts[i + 2:i + 6], "little")
                size = int.from_bytes(vts[i + 10:i + 14], "little")
                files.append((lba, size))
                vts[i + 2:i + 6] = (lba + up).to_bytes(4, "little")
                vts[i + 6:i + 10] = (lba + up).to_bytes(4, "big")
            elif vts[i + 33] > 1:
                lba = int.from_bytes(vts[i + 2:i + 6], "little")
                size = int.from_bytes(vts[i + 10:i + 14], "little")
                files.append((lba, size))
                vts[i + 2:i + 6] = (lba + up).to_bytes(4, "little")
                vts[i + 6:i + 10] = (lba + up).to_bytes(4, "big")
            i += n
        parts = [[0, bytes(img[:19 * S]).hex()], [19 * S, bytes(vts).hex()]]
        parts += [[(lba + up) * S, bytes(img[lba * S:lba * S + size]).hex()] for lba, size in files if size]
        imgs[f"dual{k}.iso"] = {"size": rng.choice([2_400_000, 2_390_000, 2_600_000]) * S, "parts": parts}
    return imgs


def burn_cases(rng, folder=None):
    out = []
    for _ in range(400):
        out.append(C("burn.calls", [_burn_call(rng)]))
    W = _Worlds(folder, "burn")
    images = _images(rng)

    def B(name, answers, blobs, sysspec, *args, files=None, **kw):
        w = W(answers, **kw)
        out.append(C("burn.world", w, files or {}, blobs, sysspec, name, *args))
        return w
    for _ in range(50):
        platform = rng.choice(["linux", "darwin", "win32", "linux"])
        which = {}
        for n in ("hdiutil", "growisofs"):
            if rng.random() < 0.6:
                which[n] = f"/usr/bin/{n}"
        B("command", [], {}, {"devices": rng.choice([[], ["/dev/sr0"], ["/dev/dvd", "/dev/sr0"]])},
          "/w/disc.iso", rng.choice([None, "/dev/sr1", "", "disk3"]), rng.choice([None, 0, 2_086_000, "auto"]),
          rng.choice([None, "max", 4, "8x", "0", ""]), rng.random() < 0.2, platform=platform, which=which)
    for _ in range(40):
        platform = rng.choice(["linux", "darwin", "win32", "linux", "linux"])
        files = {}
        for n in rng.sample(["sr0", "sr1", "sr10", "sr2", "sda", "srx", "sr\u0663"], rng.randrange(0, 5)):
            if rng.random() < 0.8:
                files[f"sys/{n}/device/vendor"] = rng.choice(["HL-DT-ST\n", "  ", "PIONEER "])
            if rng.random() < 0.6:
                files[f"sys/{n}/device/model"] = rng.choice(["DVDRAM GH24NSD1\n", "", "BD-RW BDR-XD07"])
            if not any(k.startswith(f"sys/{n}/") for k in files):
                files[f"sys/{n}"] = None
        answers = [rng.choice([{"out": rng.choice(HDIUTIL_LISTS)}, {"timeout": True}, {"missing": True},
                               {"rc": 1, "out": ""}])]
        B("drives", answers, {}, {"devices": rng.choice([[], ["/dev/dvd"]])},
          rng.choice(["{root}/sys", "{root}/nosys"]), files=files, platform=platform,
          which=rng.choice([{"hdiutil": "/usr/bin/hdiutil"}, {}]))
    names = sorted(images)
    for n in names:
        B("image_kind", [], {n: images[n]}, {}, "{root}/" + n)
        B("image_info", [], {n: images[n]}, {}, "{root}/" + n)
    B("image_kind", [], {}, {}, "{root}/none.iso")
    B("image_info", [], {}, {}, "{root}/none.iso")
    for _ in range(40):
        n = rng.choice(names)
        B("check_size", [], {n: images[n]}, {}, "{root}/" + n, rng.choice([None, "dvd", "bluray", "cd"]),
          rng.random() < 0.7)
    for n in names:
        B("find_layer_break", [], {n: images[n]}, {}, "{root}/" + n, rng.random() < 0.7)
    progress = "\n".join(rng.choice(BURN_LINES) for _ in range(6)) + "\n"
    for _ in range(120):
        n = rng.choice(["dvd.iso", "bd.iso", "plain.iso", "video0.iso", "big_dvd.iso", "huge.iso", "udf250.iso",
                        "tiny.iso", "dual1.iso", "dual4.iso", "bd30.iso"])
        if n not in images:
            n = "dvd.iso"
        platform = rng.choice(["linux", "darwin", "darwin"])
        answers = []
        for _ in range(rng.randrange(1, 5)):
            answers.append(rng.choice([
                {"out": rng.choice([progress, "", "PERCENT:50\nPERCENT:100\n"])},
                {"rc": 1, "out": rng.choice(FAIL_TEXTS) + "\n"},
                {"rc": 1, "out": "no media in /dev/sr0\n"}, {"rc": 1, "out": "No disc in the drive\n"},
                {"rc": 1, "err": "No space left on device\n"}, {"missing": True}, {"timeout": True}]))
        kw = {}
        for k, vals in (("device", [None, "/dev/sr1", "disk3"]), ("log", [None, "{root}/logs/burn.log", ""]),
                        ("layer_break", ["auto", None, 2_086_000]), ("speed", [None, "max", 4, "x"]),
                        ("test", [False, True]), ("wait_blank", [None, 0, 12, 1800]), ("item", [None, "", "/dev/sr1"])):
            if rng.random() < 0.4:
                kw[k] = rng.choice(vals)
        sysspec = {"devices": rng.choice([[], ["/dev/sr0"]]), "clock": rng.choice([[0, 0], [100, 0.5], [0, 3]])}
        if rng.random() < 0.05:
            sysspec["cancelled"] = True
        B("burn", answers, {n: images[n]}, sysspec, "{root}/" + rng.choice([n, n, n, "none.iso"]), kw,
          platform=platform, which=rng.choice([{"hdiutil": "/usr/bin/hdiutil", "growisofs": "/usr/bin/growisofs"},
                                               {"growisofs": "/usr/bin/growisofs"}, {}]))
    # a writer chosen on a Mac: the list is asked for first, and -device has
    # the path in it, or is left out (§477)
    for _ in range(40):
        listed = rng.choice(HDIUTIL_LISTS)
        lines = [x.strip() for x in listed.splitlines() if x.strip()]
        B("burn", [{"out": listed}, rng.choice([{"out": progress}, {"rc": 1, "out": rng.choice(FAIL_TEXTS) + "\n"}])],
          {"dvd.iso": images["dvd.iso"]}, {"devices": [], "clock": [0, 1]}, "{root}/dvd.iso",
          {"device": rng.choice(lines + ["IOService:/a", "A B (USB)", "PIONEER BD-RW BDR-UD03 (USB)", "x"])},
          platform="darwin", which={"hdiutil": "/usr/bin/hdiutil"})
    for _ in range(50):
        answers = [rng.choice([{"out": progress}, {"rc": 1, "out": rng.choice(FAIL_TEXTS)}, {"missing": True}])
                   for _ in range(4)]
        kw = {}
        for k, vals in (("log", [None, "{root}/logs/b.log"]), ("speed", [None, 2]), ("test", [False, True]),
                        ("layer_break", ["auto", None])):
            if rng.random() < 0.5:
                kw[k] = rng.choice(vals)
        devices = rng.choice([["/dev/sr0", "/dev/sr1"], ["/dev/sr0"], [], ["/dev/sr0", "/dev/sr0"], ["a", "b", "c"]])
        B("burn_many", answers, {"dvd.iso": images["dvd.iso"]},
          {"devices": ["/dev/sr0"], "clock": [0, 1], "cancelled": rng.random() < 0.05},
          "{root}/dvd.iso", kw, devices, platform=rng.choice(["linux", "darwin"]),
          which={"hdiutil": "/usr/bin/hdiutil", "growisofs": "/usr/bin/growisofs"})
    for c in out:
        if c["fn"] == "burn.world":
            _rooted(c)
    return out
