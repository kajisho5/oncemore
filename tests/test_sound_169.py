"""What was left by the bug hunt on 1.6.7 (DECISIONS §206, §208): a
limiter when oncemore raises the sound's level, a warning for sound
settings on a title without sound, and a recording linked again over its
dead link."""

import array
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from oncemore import clipboard, encode, web
from oncemore import build as B

from .test_gui import GuiServer
from .test_media_basics import Media, analyse, ff, onsets


def peaks(path):
    """(sample peak, true peak) of a file's sound, dBFS."""
    err = analyse(path, af="astats=measure_perchannel=none:measure_overall=Peak_level,"
                           "ebur128=peak=true:framelog=quiet")
    sample = float(re.findall(r"Peak level dB: (-?[\d.]+|-inf)", err)[-1])
    true = float(re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", err)[-1])
    return sample, true


def onset(path):
    """When the sound first reaches half its highest level, in seconds."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "48000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    x = array.array("h", raw)
    top = max(abs(v) for v in x)
    return next(i for i, v in enumerate(x) if abs(v) >= top / 2) / 48000


class TestLimiter(Media):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # a loud hall: pink noise near -12 LUFS, peaks near full scale
        ff("-f", "lavfi", "-i", "color=gray:s=320x180:r=25:d=4", "-f", "lavfi",
           "-i", "anoisesrc=r=48000:a=0.3:d=4:c=pink:seed=1", "-ac", "2", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
           os.path.join(cls.dir, "media", "loud.mp4"))
        # flash.mp4 with its beep near full scale, so the limiter works on it
        ff("-i", os.path.join(cls.dir, "media", "flash.mp4"), "-c:v", "copy", "-af", "volume=4",
           "-c:a", "aac", "-b:a", "192k", os.path.join(cls.dir, "media", "click.mp4"))

    def encode(self, p, kind="dvd"):
        """As Media.encode, and "mp4": the show as one MP4 (Build > MP4)."""
        if kind != "mp4":
            return super().encode(p, kind)
        out = os.path.join(self.work(), "show.mp4")
        web.export_mp4(p, out, mock.Mock(), joined=True, fast=True)
        return out

    def test_peaks_held(self):
        for kind in ("dvd", "bluray", "web", "mp4"):
            for src, audio in (("loud", {"gain_db": 20, "codec": "lpcm"}),
                               ("quiet", {"loudness": -10, "gain_db": 20}),
                               ("loud", {"gain_db": 20}), ("loud", {"gain_db": 3}),
                               ("quiet", {"loudness": -16, "gain_db": 4})):
                with self.subTest(kind=kind, audio=audio):
                    out = self.encode(self.project({"source": f"media/{src}.mp4",
                                                    "audio": audio}), kind)
                    sample, true = peaks(out)
                    self.assertLessEqual(sample, -1.0)
                    self.assertLessEqual(true, -1.0)

    def test_sync(self):
        for kind in ("dvd", "bluray", "web", "mp4"):
            ref = self.encode(self.project({"source": "media/click.mp4"}), kind)
            for audio in ({"gain_db": 20}, {"loudness": -16, "gain_db": 6}):
                with self.subTest(kind=kind, audio=audio):
                    out = self.encode(self.project({"source": "media/click.mp4",
                                                    "audio": audio}), kind)
                    self.assertLessEqual(peaks(out)[1], -1.0)
                    self.assertAlmostEqual(onset(out), onset(ref), delta=0.001)
                    self.assertAlmostEqual(onsets(out)[0], onsets(ref)[0], delta=0.001)


    def test_commands(self):
        def graph(audio, codec=None):
            p = self.project({"source": "media/quiet.mp4", "audio": audio})
            t = p.titles[0]
            if codec:
                t.audio_codec = codec
            return encode.audio_graph(t, {t.source: encode.probe(t.source)})[1]
        # none set, or only a lower level: as 1.6.8
        self.assertEqual(graph({}), "[0:a:0]aresample=48000,apad[a0]")
        self.assertEqual(graph({"gain_db": -6, "delay_ms": 200}),
                         "[0:a:0]aresample=48000,adelay=delays=200:all=1,volume=-6dB,apad[a0]")
        self.assertEqual(graph({"gain_db": 3}),
                         "[0:a:0]aresample=48000,volume=3dB,aresample=192000,"
                         "alimiter=limit=0.794328:level=0:latency=1,aresample=48000,apad[a0]")
        # (AAC leaves itself more room)
        self.assertIn("alimiter=limit=0.749894:", graph({"gain_db": 3}, "aac"))
        self.assertRegex(graph({"loudness": -23, "gain_db": -3}),
                         r"linear=true,volume=-3dB,alimiter=limit=0\.794328:level=0:"
                         r"latency=1,aresample=48000,apad\[a0\]$")


class TestSoundWarnings(Media):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ff("-f", "lavfi", "-i", "color=gray:s=320x180:r=25:d=2", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", os.path.join(cls.dir, "media", "silent.mp4"))

    def notes(self, title=None, titles=None):
        _, plan = B.inspect(self.project(title, titles=titles))
        return plan["warnings"], plan["warning_codes"]

    def test_no_sound(self):
        for audio in ({"delay_ms": 300}, {"loudness": -23}, {"gain_db": -4},
                      {"delay_ms": -100, "loudness": -16, "gain_db": 2}):
            with self.subTest(audio=audio):
                warnings, codes = self.notes({"source": "media/silent.mp4", "audio": audio})
                w = [x for x in warnings if "has no sound" in x]
                self.assertEqual(len(w), 1, warnings)
                self.assertTrue(w[0].startswith("titles[0].audio: "))
                self.assertEqual(codes[w[0]]["code"], "sound_none")
                self.assertEqual(codes[w[0]]["params"]["keys"], ", ".join(audio))
        # clips: only when none of them has sound
        clips = [{"source": "media/silent.mp4"}, {"source": "media/flash.mp4"}]
        t = {"id": "c", "clips": clips, "audio": {"delay_ms": 300}}
        self.assertFalse([x for x in self.notes(titles=[t])[0] if "no sound" in x])
        t["clips"] = clips[:1]
        self.assertTrue([x for x in self.notes(titles=[t])[0] if "no sound" in x])
        # a title with sound, or without these settings, is not warned about
        for title in ({"audio": {"delay_ms": 300}}, {"source": "media/silent.mp4"}):
            self.assertFalse([x for x in self.notes(title)[0] if "no sound" in x])

    def test_limiter_said(self):
        for audio, said in (({"loudness": -16, "gain_db": 6}, True),
                            ({"loudness": -10, "gain_db": 20}, True),
                            ({"loudness": -16, "gain_db": 1.5}, False),
                            ({"loudness": -16}, False), ({"gain_db": 6}, False)):
            with self.subTest(audio=audio):
                warnings, codes = self.notes({"source": "media/quiet.mp4", "audio": audio})
                w = [x for x in warnings if "limiter" in x]
                self.assertEqual(bool(w), said, warnings)
                if said:
                    self.assertEqual(codes[w[0]], {"code": "sound_limited", "params": {
                        "title": "t1", "gain": f"{audio['gain_db']:g}"}})

    def test_said_in_both_languages(self):
        with open(os.path.join(os.path.dirname(encode.__file__), "gui", "static", "app.js"),
                  encoding="utf-8") as f:
            js = f.read()
        for key in ("warn_sound_limited", "warn_sound_none"):
            self.assertEqual(js.count(f"    {key}: \""), 2, key)


class TestLinkAgain(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-169-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.elsewhere = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-169-rec-"))
        self.addCleanup(shutil.rmtree, self.elsewhere, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def link(self, path):
        code, r = self.s.call("/api/link_media", "POST", {"path": path})
        self.assertEqual(code, 200, r)
        return r["path"]

    def test_dead_link_replaced(self):
        old = os.path.join(self.elsewhere, "old", "Recital.mp4")
        new = os.path.join(self.elsewhere, "new", "Recital.mp4")
        os.makedirs(os.path.dirname(old))
        os.makedirs(os.path.dirname(new))
        shutil.copy(os.path.join(self.dir, "media", "sample_b.mp4"), old)
        rel = self.link(old)
        self.assertEqual(rel, "media/Recital.mp4")
        self.assertEqual(self.link(old), rel)                 # (the same file: the same link)
        os.rename(old, new)                                   # moved: the link is dead
        self.assertEqual(self.link(new), rel)
        self.assertEqual(os.path.realpath(os.path.join(self.dir, rel)), new)
        self.assertEqual(sorted(x for x in os.listdir(os.path.join(self.dir, "media"))
                                if x.startswith("Recital")), ["Recital.mp4"])
        # another file of that name, whose link is alive, gets a name of its own
        other = os.path.join(self.elsewhere, "Recital.mp4")
        shutil.copy(new, other)
        self.assertEqual(self.link(other), "media/Recital-2.mp4")
        # a file is never replaced, even by a link to itself
        real = os.path.join(self.dir, "media", "Kept.mp4")
        shutil.copy(new, real)
        os.remove(new)                                        # (Recital.mp4 now dead)
        kept = os.path.join(self.elsewhere, "Kept.mp4")
        shutil.copy(real, kept)
        self.assertEqual(self.link(kept), "media/Kept-2.mp4")
        self.assertFalse(os.path.islink(real))

    def test_paste_replaces_a_dead_link(self):
        media = os.path.join(self.dir, "media")
        src = os.path.join(self.elsewhere, "proj")
        os.makedirs(os.path.join(src, "media"))
        shutil.copy(os.path.join(media, "sample_b.mp4"), os.path.join(src, "media", "Show.mp4"))
        os.symlink(os.path.join(self.elsewhere, "gone.mp4"), os.path.join(media, "Show.mp4"))
        link = clipboard._linker(src, self.dir, True, {})
        self.assertEqual(link("media/Show.mp4"), "media/Show.mp4")
        self.assertEqual(os.path.realpath(os.path.join(media, "Show.mp4")),
                         os.path.join(src, "media", "Show.mp4"))
