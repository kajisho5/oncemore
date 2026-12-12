"""LPCM's bits and dither (DECISIONS §216, issue #168): a 24-bit source
keeps its 24 bits on a Blu-ray, and since §222 on a DVD (audio.lpcm_bits
auto, 16 or 24; tests/test_lpcm_dvd_24.py has the DVD's), sound
brought to fewer bits is dithered (audio.dither: triangular by default,
triangular_hp, shibata, none) instead of rounded, and a 16-bit stereo
48 kHz source left as it is is written exactly, with the commands 1.6.11
gave it.

The sound is measured in what ffmpeg makes from synthetic 24-bit tones: a
1 kHz sine at -100 dBFS (a third of a 16-bit step, which rounding turns to
silence and dither keeps) and one at -84 dBFS (two steps, which rounding
turns into harmonics and dither into a flat noise floor)."""

import array
import glob
import io
import json
import math
import os
import shutil
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from oncemore import bluray, encode, report
from oncemore import build as B
from oncemore.errors import ProjectError

from .test_media_basics import Media, ff

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

RATE = 48000


def samples(path):
    """The left channel of a file's first sound stream, in 16-bit steps."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-f", "s32le",
                          "-"], capture_output=True, check=True).stdout
    return [v / 65536 for v in array.array("i", raw)[0::2]]


def raw32(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-f", "s32le",
                          "-"], capture_output=True, check=True).stdout
    return array.array("i", raw)


def level(x, f):
    """The amplitude of the `f` Hz sine in x (Goertzel), in 16-bit steps."""
    w = 2 * math.pi * f / RATE
    c = 2 * math.cos(w)
    s1 = s2 = 0.0
    for v in x:
        s1, s2 = v + c * s1 - s2, s1
    return 2 * math.sqrt(max(0.0, s1 * s1 + s2 * s2 - c * s1 * s2)) / len(x)


def floor(x):
    """The noise floor: the median level away from 1 kHz and its harmonics."""
    lv = sorted(level(x, f) for f in (1250, 1750, 2250, 2750, 3250, 4250, 5750, 6250, 8500))
    return lv[len(lv) // 2]


def stream(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                          "stream=codec_name,bits_per_raw_sample,sample_fmt,bit_rate", "-of", "json", path],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"][0]


class TestPlan(unittest.TestCase):
    """What a title's sources make of its bits and dither (no ffmpeg)."""

    def title(self, **kw):
        return SimpleNamespace(**dict(dict(lpcm_bits="auto", dither=None, audio_gain=0.0,
                                           loudness=None, clips=[]), **kw))

    S24 = {"bits": 24, "sample_fmt": "s32", "rate": 48000, "channels": 2}
    S16 = {"bits": 16, "sample_fmt": "s16", "rate": 48000, "channels": 2}
    AAC = {"bits": 0, "sample_fmt": "fltp", "rate": 48000, "channels": 2}

    def test_plan(self):
        plan = encode.lpcm_plan
        t = self.title()
        self.assertEqual(plan(t, [self.S24], True), (24, None, True))
        # (a DVD keeps 24 bits too since §222)
        self.assertEqual(plan(t, [self.S24], False), (24, None, True))
        self.assertEqual(plan(self.title(lpcm_bits=16), [self.S24], False),
                         (16, "triangular", True))
        self.assertEqual(plan(t, [self.S16], True), (16, None, False))
        self.assertEqual(plan(t, [self.S16], False), (16, None, False))
        # (lossy sound decodes to float: more than 16 bits reach the encoder)
        self.assertEqual(plan(t, [self.AAC], True), (16, "triangular", False))
        self.assertEqual(plan(t, [dict(self.S16, rate=44100)], False), (16, "triangular", False))
        self.assertEqual(plan(t, [dict(self.S16, channels=6)], False), (16, "triangular", False))
        self.assertEqual(plan(self.title(audio_gain=-3.0), [self.S16], False),
                         (16, "triangular", False))
        self.assertEqual(plan(self.title(lpcm_bits=16), [self.S24], True),
                         (16, "triangular", True))
        self.assertEqual(plan(self.title(lpcm_bits=24), [self.S16], True), (24, None, False))
        self.assertEqual(plan(self.title(lpcm_bits=24), [self.S16], False), (24, None, False))
        self.assertEqual(plan(self.title(lpcm_bits=16, dither="shibata"), [self.S24], False),
                         (16, "shibata", True))
        self.assertEqual(plan(self.title(lpcm_bits=16, dither="none"), [self.S24], False),
                         (16, "none", True))
        # (nothing to dither: a set dither changes nothing)
        self.assertEqual(plan(self.title(dither="shibata"), [self.S16], False), (16, None, False))

    def test_filters(self):
        t = self.title(lpcm_depth=16, lpcm_dither=None)
        self.assertEqual(encode.lpcm_filter(t), encode.LPCM_FRAME_FILTER)
        self.assertEqual(encode.lpcm_filter(t, bd=True), "")
        t = self.title(lpcm_depth=16, lpcm_dither="triangular_hp")
        self.assertEqual(encode.lpcm_filter(t),
                         "aformat=sample_fmts=fltp,aresample=48000:dither_method=triangular_hp,"
                         "aformat=sample_fmts=s16:channel_layouts=stereo,asetnsamples=n=80:p=0")
        # ("none" through interleaved float: an arm64 Mac's planar one rounds
        # down, §216)
        t = self.title(lpcm_depth=16, lpcm_dither="none")
        self.assertEqual(encode.lpcm_filter(t),
                         "aformat=sample_fmts=flt,aresample=48000,"
                         "aformat=sample_fmts=s16:channel_layouts=stereo,asetnsamples=n=80:p=0")
        t = self.title(lpcm_depth=24, lpcm_dither=None)
        self.assertEqual(encode.lpcm_filter(t, bd=True),
                         "aresample=48000,aformat=sample_fmts=s32:channel_layouts=stereo")
        bd = SimpleNamespace(audio_passthrough=False, audio_codec="lpcm", lpcm_depth=24)
        self.assertEqual(bluray.audio_codec_args(bd, 0)[:4],
                         ["-c:a:0", "pcm_bluray", "-sample_fmt:a:0", "s32"])
        bd.lpcm_depth = 16
        self.assertEqual(bluray.audio_codec_args(bd, 0)[:4],
                         ["-c:a:0", "pcm_bluray", "-sample_fmt:a:0", "s16"])


class TestSound(Media):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        m = os.path.join(cls.dir, "media")
        for name, amp in (("faint", 1e-5), ("low", 10 ** (-84 / 20))):
            sine = f"{amp}*sin(2*PI*1000*t)"
            ff("-f", "lavfi", "-i", "color=gray:s=320x180:r=25:d=3", "-f", "lavfi",
               "-i", f"aevalsrc={sine}|{sine}:s=48000:d=3", "-c:v", "libx264",
               "-pix_fmt", "yuv420p", "-c:a", "pcm_s24le", "-shortest", f"{m}/{name}.mkv")
        # a 16-bit stereo 48 kHz recording
        ff("-f", "lavfi", "-i", "color=gray:s=320x180:r=25:d=3", "-f", "lavfi",
           "-i", "anoisesrc=r=48000:a=0.1:d=3:seed=7", "-ac", "2", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", "-shortest", f"{m}/cd.mkv")

    def lpcm(self, src, kind, **audio):
        p = self.project({"source": f"media/{src}.mkv", "audio": dict(codec="lpcm", **audio)})
        return p, self.encode(p, kind)

    def test_blu_ray_keeps_24_bits(self):
        p, out = self.lpcm("faint", "bluray")
        self.assertEqual((p.titles[0].lpcm_depth, p.titles[0].lpcm_dither), (24, None))
        self.assertEqual(stream(out)["bits_per_raw_sample"], "24")
        src = raw32(os.path.join(self.dir, "media", "faint.mkv"))
        got = raw32(out)
        self.assertGreater(len(got), len(src) - 2 * RATE // 10)
        n = len(src) - 2 * RATE // 10
        self.assertEqual(got[:n], src[:n])          # every sample, all 24 bits

    def test_blu_ray_bits_asked(self):
        p, out = self.lpcm("faint", "bluray", lpcm_bits=16)
        self.assertEqual(stream(out)["sample_fmt"], "s16")
        self.assertEqual(p.titles[0].lpcm_dither, "triangular")
        x = samples(out)[RATE // 2:RATE // 2 + RATE]
        self.assertGreater(level(x, 1000), 20 * floor(x))
        p, out = self.lpcm("cd", "bluray", lpcm_bits=24)
        self.assertEqual(stream(out)["bits_per_raw_sample"], "24")

    # (a DVD writes a 24-bit source at 16 bits when 16 is asked for, §222)
    def test_dvd_dithered(self):
        p, out = self.lpcm("faint", "dvd", lpcm_bits=16)
        t = p.titles[0]
        self.assertEqual((t.lpcm_depth, t.lpcm_dither), (16, "triangular"))
        self.assertEqual(stream(out)["bits_per_raw_sample"], "16")
        x = samples(out)[RATE // 2:RATE // 2 + RATE]
        # the tone a third of a step high is still there, in a dither's noise
        self.assertAlmostEqual(level(x, 1000), 0.328, delta=0.06)
        self.assertGreater(level(x, 1000), 20 * floor(x))
        # rounded (dither none) it is silence
        p, out = self.lpcm("faint", "dvd", lpcm_bits=16, dither="none")
        self.assertEqual(p.titles[0].lpcm_dither, "none")
        self.assertFalse(any(samples(out)))

    def test_dvd_no_harmonics(self):
        for dither in (None, "triangular_hp", "shibata"):
            with self.subTest(dither=dither):
                _, out = self.lpcm("low", "dvd", lpcm_bits=16,
                                   **({"dither": dither} if dither else {}))
                x = samples(out)[RATE // 2:RATE // 2 + RATE]
                self.assertAlmostEqual(level(x, 1000), 2.07, delta=0.1)
                noise = floor(x)
                for f in (3000, 5000, 7000):
                    self.assertLess(level(x, f), 4 * noise, (f, level(x, f), noise))
        # rounded: the harmonics stand far above the floor
        _, out = self.lpcm("low", "dvd", lpcm_bits=16, dither="none")
        x = samples(out)[RATE // 2:RATE // 2 + RATE]
        self.assertGreater(max(level(x, f) for f in (3000, 5000, 7000)), 0.05)

    def test_16_bit_source_exact(self):
        src = raw32(os.path.join(self.dir, "media", "cd.mkv"))
        n = len(src) - 2 * RATE // 10
        for kind in ("dvd", "bluray"):
            with self.subTest(kind=kind):
                p, out = self.lpcm("cd", kind)
                t = p.titles[0]
                self.assertEqual((t.lpcm_depth, t.lpcm_dither), (16, None))
                self.assertEqual(raw32(out)[:n], src[:n])
                # the commands 1.6.11 gave
                graph = encode.audio_graph(t, {t.source: encode.probe(t.source)},
                                           bd=kind == "bluray")[1]
                self.assertEqual(graph, "[0:a:0]aresample=48000,apad" +
                                 ("" if kind == "bluray" else "," + encode.LPCM_FRAME_FILTER) +
                                 "[a0]")

    def test_dvd_warns(self):
        # a DVD keeps 24 bits since §222: nothing to say for auto, and 16
        # asked for is what was asked (the lpcm_dvd_16 warning is gone)
        for audio in ({"codec": "lpcm"}, {"codec": "lpcm", "lpcm_bits": 16}, {"codec": "ac3"}):
            p = self.project({"source": "media/faint.mkv", "audio": audio})
            _, plan = B.inspect(p)
            self.assertFalse([x for x in plan["warnings"] if "16 bits" in x], audio)
            self.assertNotIn("lpcm_dvd_16", json.dumps(plan["warning_codes"]))
        self.assertEqual(p.titles[0].audio_codec, "ac3")
        p = self.project({"source": "media/faint.mkv", "audio": {"codec": "lpcm"}})
        B.inspect(p)
        self.assertEqual(p.titles[0].lpcm_depth, 24)
        _, plan = B.inspect(self.project({"source": "media/faint.mkv",
                                          "audio": {"codec": "lpcm"}}), bd=True)
        self.assertFalse([x for x in plan["warnings"] if "16 bits" in x])

    def test_blu_ray_falls_back_when_it_does_not_fit(self):
        real = bluray.plan

        def plan(items, *a, **k):
            if any(audio > 1_536_000 for _, audio, *_ in items):
                raise ProjectError("content does not fit", code="not_fit")
            return real(items, *a, **k)
        titles = [{"id": "a", "source": "media/faint.mkv", "audio": {"codec": "lpcm"}},
                  {"id": "b", "source": "media/cd.mkv", "audio": {"codec": "lpcm"}}]
        p = self.project(titles=titles)
        with mock.patch.object(bluray, "plan", plan):
            _, out = B.inspect(p, bd=True)
        a = p.titles[0]
        self.assertEqual((a.lpcm_depth, a.lpcm_dither), (16, "triangular"))
        w = [x for x in out["warnings"] if x.startswith("titles[0].audio: 24-bit LPCM")]
        self.assertEqual(len(w), 1, out["warnings"])
        self.assertEqual(out["warning_codes"][w[0]]["code"], "lpcm_fit_16")
        # asked for 24: not lowered, the error stands
        titles[0]["audio"]["lpcm_bits"] = 24
        with mock.patch.object(bluray, "plan", plan):
            with self.assertRaises(ProjectError):
                B.inspect(self.project(titles=titles), bd=True)

    def test_cache_key(self):
        p = self.project({"source": "media/cd.mkv", "audio": {"codec": "lpcm"}})
        t = p.titles[0]
        info = B.inspect(p)[0][t.id]
        before = B.title_cache_key(p, t, info, 4_000_000, True)
        self.assertNotIn("lpcm", json.dumps(before))
        t.lpcm_dither = "triangular"
        self.assertNotEqual(B.title_cache_key(p, t, info, 4_000_000, True), before)


class TestDiscs(Media):
    """Whole discs from a 24-bit source: the DVD's stream and its IFO say 24
    bits since §222 (vtskit 0.6.0 takes the depth from the packets), the
    Blu-ray's stream 24."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        sine = "1e-5*sin(2*PI*1000*t)"
        ff("-f", "lavfi", "-i", "color=gray:s=320x180:r=25:d=3", "-f", "lavfi",
           "-i", f"aevalsrc={sine}|{sine}:s=48000:d=3", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-c:a", "pcm_s24le", "-shortest",
           os.path.join(cls.dir, "media", "faint.mkv"))

    def test_discs(self):
        p = self.project({"source": "media/faint.mkv", "audio": {"codec": "lpcm"}})
        quiet = report.Reporter(out=io.StringIO(), err=io.StringIO())
        dvd = self.work()
        B.build(p, dvd, quiet, fast=True, cache=False)
        vob = os.path.join(dvd, "title.vob")
        with open(vob, "wb") as w:
            for part in sorted(glob.glob(os.path.join(dvd, "VIDEO_TS", "VTS_01_[1-9].VOB"))):
                with open(part, "rb") as r:
                    shutil.copyfileobj(r, w)
        self.assertEqual(stream(vob)["bits_per_raw_sample"], "24")
        with open(os.path.join(dvd, "VIDEO_TS", "VTS_01_0.IFO"), "rb") as f:
            ifo = f.read()
        # (the title's first audio attributes, dvdinfo ifo.html: LPCM, its
        # quantization 2 = 24 bits, 48 kHz, 2 channels)
        self.assertEqual(ifo[0x204] >> 5, 4)
        self.assertEqual(ifo[0x205], 0x81)
        x = samples(vob)[RATE // 2:RATE // 2 + RATE]
        self.assertGreater(level(x, 1000), 20 * floor(x))
        p = self.project({"source": "media/faint.mkv", "audio": {"codec": "lpcm"}})
        bd = self.work()
        B.build_bluray(p, bd, quiet, fast=True, cache=False)
        clip = max(glob.glob(os.path.join(bd, "BDMV", "STREAM", "*.m2ts")), key=os.path.getsize)
        self.assertEqual(stream(clip)["codec_name"], "pcm_bluray")
        self.assertEqual(stream(clip)["bits_per_raw_sample"], "24")
        self.assertEqual(stream(clip)["bit_rate"], "2304000")


class TestApp(unittest.TestCase):
    def test_said_in_both_languages(self):
        with open(os.path.join(os.path.dirname(encode.__file__), "gui", "static", "app.js"),
                  encoding="utf-8") as f:
            js = f.read()
        for key in ("lpcm_bits", "lpcm_bits_auto", "dither", "dither_shibata", "dither_none",
                    "lpcm_hint", "warn_lpcm_rate_16", "warn_lpcm_fit_16", "err_lpcm_bits",
                    "err_dither", "err_lpcm_rate"):
            self.assertEqual(js.count(f" {key}: \""), 2, key)

    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_fields(self):
        from .test_gui import GuiServer, TestGuiBrowser
        d = tempfile.mkdtemp(prefix="oncemore-lpcm-gui-")
        self.addCleanup(shutil.rmtree, d, True)
        s = GuiServer(d)
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {"sample": True})
        path = os.path.join(d, "project.oncemore.json")

        def project():
            with open(path, encoding="utf-8") as f:
                return json.load(f)

        def until(page, test, what):
            for _ in range(150):
                if test(project()):
                    return
                page.wait_for_timeout(100)
            raise AssertionError(f"{what}: {json.dumps(project()['titles'][0])}")
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{s.base}/#token={s.app.token}")
            page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
            page.locator("#ti-delay").wait_for()
            self.assertEqual(page.locator("#ti-lpcm-bits").count(), 0)   # (AC-3)
            page.select_option("#inspector [data-k='audio.codec']", "lpcm")
            page.locator("#ti-lpcm-bits").wait_for()
            self.assertIn("LPCM のビット数", page.inner_text("#inspector"))
            self.assertIn("ディザー", page.inner_text("#inspector"))
            page.select_option("#ti-lpcm-bits", "24")
            until(page, lambda x: x["titles"][0]["audio"].get("lpcm_bits") == 24, "24")
            page.select_option("#ti-dither", "shibata")
            until(page, lambda x: x["titles"][0]["audio"].get("dither") == "shibata", "dither")
            self.assertTrue(s.app.check(project())["valid"])
            # the defaults leave no key
            page.select_option("#ti-lpcm-bits", "")
            page.select_option("#ti-dither", "")
            until(page, lambda x: not {"lpcm_bits", "dither"} & set(x["titles"][0]["audio"]),
                  "defaults")
            page.select_option("#ti-lpcm-bits", "16")
            until(page, lambda x: x["titles"][0]["audio"].get("lpcm_bits") == 16, "16")
            # another codec: LPCM's keys go with it
            page.select_option("#inspector [data-k='audio.codec']", "ac3")
            until(page, lambda x: x["titles"][0]["audio"].get("codec") == "ac3"
                  and not {"lpcm_bits", "dither"} & set(x["titles"][0]["audio"]), "ac3")
            self.assertEqual(page.locator("#ti-lpcm-bits").count(), 0)
            browser.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
