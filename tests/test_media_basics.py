"""Missing basics of a recital disc (DECISIONS §200): the sound moved against
the picture (audio.delay_ms), brought to a loudness or made louder
(audio.loudness, audio.gain_db), a phone's HDR video tone-mapped to SDR
(tone_map), the show as one MP4 with chapters (`oncemore export-mp4`, Build >
MP4), a recording linked instead of copied, the output folder
(disc.output_folder) and the burn speed (disc.burn_speed, `burn --speed`).

The sound and the picture are measured in what ffmpeg makes from synthetic
sources: a flash with a beep, quiet pink noise, a PQ / HLG grey. A project
that sets none of the new keys gets the commands it got before."""

import copy
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.parse
from unittest import mock

from oncemore import bluray, burn, cli, encode, tools, web
from oncemore import build as B
from oncemore.errors import OncemoreError, ProjectError
from oncemore.project import build_project

from .helpers import have, small_image
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)


def analyse(path, vf=None, af=None):
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-i", path]
    cmd += (["-vf", vf] if vf else ["-vn"]) + (["-af", af] if af else ["-an"])
    return subprocess.run(cmd + ["-f", "null", "-"], capture_output=True, text=True).stderr


def onsets(path):
    """(when the picture turns white, when the sound starts) in a file."""
    err = analyse(path, "blackdetect=d=0.1:pix_th=0.3", "silencedetect=n=-30dB:d=0.1")
    return (float(re.findall(r"black_end:([\d.]+)", err)[0]),
            float(re.findall(r"silence_end: ([\d.]+)", err)[0]))


def lufs(path):
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", analyse(path, af="ebur128"))[-1])


def stat(path, key="YAVG"):
    err = analyse(path, f"signalstats,metadata=print:key=lavfi.signalstats.{key}")
    return float(re.findall(key + r"=([\d.]+)", err)[2])


def chapters(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_chapters", "-show_format",
                          "-print_format", "json", path], capture_output=True, text=True).stdout
    info = json.loads(out)
    return ([(round(float(c["start_time"]), 2), c.get("tags", {}).get("title"))
             for c in info["chapters"]], float(info["format"]["duration"]))


class Media(unittest.TestCase):
    """A project folder with synthetic sources (made once per class)."""

    @classmethod
    def setUpClass(cls):
        if not have("ffmpeg", "ffprobe"):
            raise unittest.SkipTest("needs ffmpeg")
        cls.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-media-"))
        m = os.path.join(cls.dir, "media")
        os.makedirs(m)
        # black for 2 s then white; silence for 2 s then a beep (in step)
        ff("-f", "lavfi", "-i", "color=black:s=320x180:r=25:d=5", "-f", "lavfi",
           "-i", "sine=f=1000:r=48000:d=5", "-filter_complex",
           "[0:v]geq=lum='if(gte(T,2),235,16)':cb=128:cr=128[v];"
           "[1:a]volume='if(gte(t,2),0.5,0)':eval=frame[a]", "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", f"{m}/flash.mp4")
        # a quiet hall: pink noise near -49 LUFS
        ff("-f", "lavfi", "-i", "color=gray:s=320x180:r=25:d=6", "-f", "lavfi",
           "-i", "anoisesrc=r=48000:a=0.02:d=6:c=pink", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", f"{m}/quiet.mp4")
        # a phone's HDR: grey at 100 nits in PQ (code 509 of 1023), and the
        # BT.2020 red of HLG at 75 % (Y'CbCr 237, 418, 848). Tagged three
        # ways, so every ffmpeg keeps it: on the frames (setparams), on the
        # encoder, and in the H.264 bitstream's VUI (h264_metadata: 9 is
        # BT.2020, 16 PQ, 18 HLG), which the decoder reads whatever the
        # container or the ffmpeg version says
        for name, trc, vui, (y, cb, cr) in (("pq", "smpte2084", 16, (509, 512, 512)),
                                            ("hlg", "arib-std-b67", 18, (237, 418, 848))):
            ff("-f", "lavfi", "-i", "color=black:s=320x180:r=25:d=1", "-f", "lavfi",
               "-i", "anullsrc=r=48000:cl=stereo", "-t", "1",
               "-vf", f"format=yuv420p10le,geq=lum={y}:cb={cb}:cr={cr},"
                      f"setparams=color_primaries=bt2020:color_trc={trc}:colorspace=bt2020nc"
                      ":range=tv", "-c:v", "libx264",
               "-pix_fmt", "yuv420p10le", "-color_trc", trc, "-color_primaries", "bt2020",
               "-colorspace", "bt2020nc", "-color_range", "tv",
               "-bsf:v", f"h264_metadata=colour_primaries=9:transfer_characteristics={vui}"
                         ":matrix_coefficients=9",
               "-c:a", "aac", f"{m}/{name}.mp4")
            tags = json.loads(subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                 "stream=color_transfer,color_primaries", "-of", "json", f"{m}/{name}.mp4"],
                capture_output=True, text=True).stdout)["streams"][0]
            if tags.get("color_transfer") != trc:      # the fixture itself
                raise RuntimeError(f"{name}.mp4 is not tagged HDR: {tags}")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def project(self, title=None, disc=None, titles=None):
        d = {"version": 1, "disc": dict({"label": "T", "standard": "PAL", "aspect": "16:9"},
                                        **(disc or {})),
             "titles": titles or [dict({"id": "t1", "source": "media/flash.mp4"}, **(title or {}))]}
        return build_project(d, os.path.join(self.dir, "project.oncemore.json"))

    def work(self):
        w = tempfile.mkdtemp(prefix="w-", dir=self.dir)
        self.addCleanup(shutil.rmtree, w, True)
        return w

    def encode(self, p, kind="dvd"):
        """The project's first title encoded for a DVD, a Blu-ray or the web."""
        t, w = p.titles[0], self.work()
        info = B.inspect(p, bd=kind != "dvd", web=kind == "web")[0][t.id]
        if kind == "dvd":
            out = os.path.join(w, "t.mpg")
            encode.encode_title(t, info, p.disc, 4_000_000, out, w, two_pass=False)
        elif kind == "bluray":
            out = os.path.join(w, "t.m2ts")
            bluray.encode_title(t, info, p.disc, 20_000_000, out, w, fast=True)
        else:
            out = os.path.join(w, "t.mp4")
            web.encode_title(t, info, p.disc, out, w, fast=True)
        return out


class TestAudioDelay(Media):
    def test_beep_moved_against_the_flash(self):
        # the flash and the beep are 2 s in; the beep comes `delay` later
        for kind in ("dvd", "bluray", "web"):
            for ms in (500, -500):
                with self.subTest(kind=kind, ms=ms):
                    out = self.encode(self.project({"audio": {"delay_ms": ms}}), kind)
                    flash, beep = onsets(out)
                    self.assertAlmostEqual(flash, 2.0, delta=0.08)
                    self.assertAlmostEqual(beep - flash, ms / 1000, delta=0.06)
        flash, beep = onsets(self.encode(self.project(), "dvd"))
        self.assertAlmostEqual(beep - flash, 0.0, delta=0.06)

    def test_clips_joined_sound_moved(self):
        t = {"id": "t1", "clips": [{"source": "media/flash.mp4", "out": 3},
                                   {"source": "media/flash.mp4", "in": 1}],
             "audio": {"delay_ms": 300}}
        p = self.project(titles=[t])
        flash, beep = onsets(self.encode(p, "dvd"))
        self.assertAlmostEqual(beep - flash, 0.3, delta=0.06)

    def test_chapters_and_picture_keep_their_times(self):
        cmds = {}
        for ms in (0, 700):
            p = self.project({"chapters": [0, 2, 4], "audio": {"delay_ms": ms}})
            t = p.titles[0]
            cmds[ms] = encode._video_args(t, p.disc, 4_000_000, "pal-dvd", "progressive")
        self.assertEqual(cmds[0], cmds[700])
        self.assertIn("-force_key_frames", cmds[700])

    def test_none_set_is_as_before(self):
        p = self.project()
        t = p.titles[0]
        _, graph, _ = encode.audio_graph(t, {t.source: encode.probe(t.source)})
        self.assertEqual(graph, "[0:a:0]aresample=48000,apad[a0]")
        self.assertEqual((t.audio_delay, t.audio_gain, t.loudness, t.tone_map), (0, 0.0, None, True))
        self.assertEqual(encode.sound_filters(t), "")

    def test_checked(self):
        with self.assertRaises(ProjectError) as e:
            self.project({"audio": {"delay_ms": 2500.5}})   # (2500 is taken since §316)
        self.assertIn("titles[0].audio.delay_ms", str(e.exception.issues))
        with self.assertRaises(ProjectError) as e:
            self.project({"audio": {"passthrough": True, "delay_ms": 100}})
        self.assertIn("sound_copied", json.dumps(e.exception.issues))


class TestLoudness(Media):
    def test_brought_to_the_target(self):
        src = lufs(os.path.join(self.dir, "media", "quiet.mp4"))
        self.assertLess(src, -40)
        for kind, target in (("dvd", -23), ("web", -16), ("bluray", -23)):
            with self.subTest(kind=kind, target=target):
                p = self.project({"source": "media/quiet.mp4", "audio": {"loudness": target}})
                self.assertAlmostEqual(lufs(self.encode(p, kind)), target, delta=1.0)

    def test_gain(self):
        plain = lufs(self.encode(self.project({"source": "media/quiet.mp4"})))
        louder = lufs(self.encode(self.project({"source": "media/quiet.mp4",
                                                "audio": {"gain_db": 6}})))
        self.assertAlmostEqual(louder - plain, 6.0, delta=0.5)
        both = lufs(self.encode(self.project({"source": "media/quiet.mp4",
                                              "audio": {"loudness": -23, "gain_db": -3}})))
        self.assertAlmostEqual(both, -26, delta=1.0)

    def test_two_passes_measured_once(self):
        p = self.project({"source": "media/quiet.mp4", "audio": {"loudness": -23}})
        t = p.titles[0]
        probes = {t.source: encode.probe(t.source)}
        encode._LOUDNESS.clear()
        _, graph, _ = encode.audio_graph(t, probes)
        # (the limiter after it, DECISIONS §208)
        self.assertRegex(graph, r"loudnorm=I=-23:TP=-1\.5:LRA=20:measured_I=-4\d\.\d+:.*"
                                r"linear=true,alimiter=[^,]*:latency=1,aresample=48000,apad")
        with mock.patch.object(tools, "run", side_effect=AssertionError("measured again")):
            self.assertEqual(encode.audio_graph(t, probes)[1], graph)

    def test_cache_key(self):
        p = self.project({"source": "media/quiet.mp4"})
        info = encode.probe(p.titles[0].source)
        plain = B.title_cache_key(p, p.titles[0], info, 4_000_000, False)
        p2 = self.project({"source": "media/quiet.mp4", "audio": {"loudness": -23}})
        self.assertNotEqual(B.title_cache_key(p2, p2.titles[0], info, 4_000_000, False), plain)


class TestHdr(Media):
    def test_probe(self):
        self.assertEqual(encode.probe(os.path.join(self.dir, "media", "pq.mp4"))["hdr"], "pq")
        self.assertEqual(encode.probe(os.path.join(self.dir, "media", "hlg.mp4"))["hdr"], "hlg")
        # the key is always there: None for SDR
        self.assertIsNone(encode.probe(os.path.join(self.dir, "media", "flash.mp4"))["hdr"])

    def test_probe_without_the_stream_field(self):
        # an ffprobe (or a container) that gives the stream no color_transfer:
        # the first frame's tag is read, then HDR10's mastering display data
        pq = os.path.join(self.dir, "media", "pq.mp4")
        hlg = os.path.join(self.dir, "media", "hlg.mp4")
        bare = {"index": 0, "pix_fmt": "yuv420p10le"}
        self.assertEqual(encode._hdr(pq, dict(bare)), "pq")
        self.assertEqual(encode._hdr(hlg, dict(bare, color_transfer="unknown")), "hlg")
        flash = os.path.join(self.dir, "media", "flash.mp4")
        self.assertIsNone(encode._hdr(flash, {"index": 0, "pix_fmt": "yuv420p10le"}))
        self.assertEqual(encode._hdr(flash, {"index": 0, "color_primaries": "bt2020",
                                             "side_data_list": [{"side_data_type":
                                                                 "Mastering display metadata"}]}),
                         "pq")
        # an 8-bit picture with no tags, or a known SDR transfer: no second ffprobe
        with mock.patch.object(encode.subprocess, "run", side_effect=AssertionError):
            self.assertIsNone(encode._hdr(pq, {"index": 0, "pix_fmt": "yuv420p"}))
            self.assertIsNone(encode._hdr(pq, dict(bare, color_transfer="bt709")))

    @unittest.skipUnless(have("ffmpeg") and " zscale " in subprocess.run(
        ["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout,
        "needs ffmpeg with zimg (CI's has it)")
    def test_tone_mapped_not_washed_out(self):
        # 100 nits (a white shirt in a phone's PQ video) is mid grey when the
        # PQ code is shown as SDR; tone-mapped it is bright. HLG's grey shows
        # about right as it is, but its BT.2020 colours shown as BT.709 are
        # pale; converted, the red is redder
        for name, key, more in (("pq", "YAVG", 15), ("hlg", "SATAVG", 6)):
            for kind in ("dvd", "bluray", "web"):
                with self.subTest(name=name, kind=kind):
                    mapped = stat(self.encode(self.project({"source": f"media/{name}.mp4"}),
                                              kind), key)
                    flat = stat(self.encode(self.project({"source": f"media/{name}.mp4",
                                                          "tone_map": False}), kind), key)
                    self.assertGreater(mapped, flat + more, (mapped, flat))

    def test_filters(self):
        info = encode.probe(os.path.join(self.dir, "media", "pq.mp4"))
        disc = self.project().disc
        with mock.patch.object(tools, "has_filter", lambda name, ffmpeg=None: True):
            vf = encode.fit_filter(info, disc)
            self.assertTrue(vf.startswith("setparams=color_primaries=bt2020:color_trc=smpte2084"))
            self.assertIn("tonemap=tonemap=hable", vf)
        self.assertNotIn("tonemap", encode.fit_filter(info, disc, tone_map=False))
        # (an ffmpeg without zimg: the BT.2020 colours read rightly, and a warning)
        with mock.patch.object(tools, "has_filter", lambda name, ffmpeg=None: False):
            vf = encode.fit_filter(info, disc)
            self.assertTrue(vf.startswith("scale=in_color_matrix=bt2020"))
            p = self.project({"source": "media/pq.mp4"})
            _, plan = B.inspect(p, bd=True)
            self.assertTrue(any("HDR" in w and "zscale" in w for w in plan["warnings"]))
        # a picture that is not HDR: the chain it had
        sdr = encode.probe(os.path.join(self.dir, "media", "flash.mp4"))
        self.assertEqual(encode.fit_filter(sdr, disc),
                         encode.fit_filter(sdr, disc, tone_map=False))
        # a Blu-ray never copies an HDR picture as it is
        self.assertIn("the picture is HDR (PQ), and a Blu-ray is SDR",
                      bluray.copy_compliance(dict(info, codec="h264", profile="High"), (25, 1)))

    def test_rotation_still_fixed(self):
        # (§193: a phone held upright; confirmed, not changed here)
        self.assertEqual(encode._rotation({"side_data_list": [{"rotation": -90}]}), 90)


class TestExportMp4(Media):
    def titles(self):
        return [{"id": "open", "name": "Opening", "source": "media/flash.mp4",
                 "chapters": [0, {"time": 2, "name": "Beep"}]},
                {"id": "hall", "name": "Hall", "source": "media/quiet.mp4", "chapters": [0, 3]}]

    def test_one_per_title(self):
        p = self.project(titles=self.titles())
        out = os.path.join(self.work(), "mp4")
        res = web.export_mp4(p, out, mock.Mock(), fast=True)
        self.assertEqual(sorted(os.listdir(out)), ["hall.mp4", "open.mp4"])
        self.assertEqual(chapters(os.path.join(out, "open.mp4"))[0],
                         [(0.0, "Chapter 1"), (2.0, "Beep")])
        self.assertEqual(chapters(os.path.join(out, "hall.mp4"))[0],
                         [(0.0, "Chapter 1"), (3.0, "Chapter 2")])
        self.assertEqual(res["files"], [os.path.join(out, "open.mp4"), os.path.join(out, "hall.mp4")])

    def test_joined(self):
        for aspects in ((None, None), (None, "4:3")):        # (copied; made again)
            with self.subTest(aspects=aspects):
                ts = self.titles()
                if aspects[1]:
                    ts[1]["aspect"] = aspects[1]
                p = self.project(titles=ts)
                out = os.path.join(self.work(), "show.mp4")
                web.export_mp4(p, out, mock.Mock(), joined=True, fast=True)
                chaps, length = chapters(out)
                self.assertEqual([n for _, n in chaps], ["Opening", "Beep", "Hall", "Hall 2"])
                self.assertEqual([round(t) for t, _ in chaps], [0, 2, 5, 8])
                self.assertAlmostEqual(length, 11.0, delta=0.2)

    def test_cli(self):
        path = os.path.join(self.dir, "cli.oncemore.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "T", "standard": "PAL", "aspect": "16:9"},
                       "titles": self.titles()}, f)
        out = os.path.join(self.work(), "one.mp4")
        self.assertEqual(cli.main(["export-mp4", path, "-o", out, "--joined", "--title", "hall",
                                   "--fast", "--json"]), 0)
        self.assertEqual(chapters(out)[0], [(0.0, "Hall"), (3.0, "Hall 2")])
        self.assertEqual(cli.main(["export-mp4", path, "-o", out, "--title", "nope", "--json"]), 1)

    def test_ffmetadata_escaped(self):
        text = web.ffmetadata([(0, 1.5, "A=B; #1 \\ end")], "Show")
        self.assertIn("title=A\\=B\\; \\#1 \\\\ end", text)
        self.assertIn("START=0\nEND=1500", text)


class TestBurnSpeed(unittest.TestCase):
    def test_commands(self):
        with mock.patch.object(tools, "is_macos", lambda: True), \
                mock.patch.object(tools, "find", lambda name: f"/usr/bin/{name}"):
            self.assertEqual(burn.command("/x.iso"), ["/usr/bin/hdiutil", "burn", "/x.iso",
                                                      "-forceclose"])
            self.assertEqual(burn.command("/x.iso", speed=4)[-2:], ["-speed", "4"])
            self.assertEqual(burn.command("/x.iso", speed="max")[-2:], ["-speed", "max"])
        with mock.patch.object(tools, "is_macos", lambda: False), \
                mock.patch.object(burn.sys, "platform", "linux"), \
                mock.patch.object(tools, "find", lambda name: f"/usr/bin/{name}"):
            self.assertEqual(burn.command("/x.iso", "/dev/sr0"),
                             ["/usr/bin/growisofs", "-dvd-compat", "-Z", "/dev/sr0=/x.iso"])
            self.assertEqual(burn.command("/x.iso", "/dev/sr0", speed="8x"),
                             ["/usr/bin/growisofs", "-dvd-compat", "-speed=8", "-Z",
                              "/dev/sr0=/x.iso"])
            # (growisofs goes as fast as it can without -speed)
            self.assertEqual(burn.command("/x.iso", "/dev/sr0", speed="max"),
                             burn.command("/x.iso", "/dev/sr0"))
        for bad in (0, -1, "fast", "2.5"):   # (17 is taken since §315)
            with self.assertRaises(OncemoreError):
                burn.check_speed(bad)

    def test_cli_passes_it(self):
        seen = []
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        iso = os.path.join(tmp, "x.iso")
        open(iso, "wb").close()
        with mock.patch.object(burn, "burn", lambda *a, **k: seen.append(k) or
                               {"burned": iso, "device": None}):
            self.assertEqual(cli.main(["burn", iso, "--speed", "4", "--json"]), 0)
            self.assertEqual(cli.main(["burn", iso, "--json"]), 0)
        self.assertEqual(seen[0]["speed"], "4")
        self.assertNotIn("speed", seen[1])          # (as before: the writer chooses)


class TestAppApi(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-media-app-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")
        self.elsewhere = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-recordings-"))
        self.addCleanup(shutil.rmtree, self.elsewhere, True)

    def finish(self, job, tries):
        for _ in range(tries):
            code, r = self.s.call(f"/api/jobs/{job}")
            if r["done"]:
                return r
            time.sleep(0.5)
        self.fail("the job did not finish")

    def test_link_instead_of_copy(self):
        big = os.path.join(self.elsewhere, "Recital 2026.mp4")
        shutil.copy(os.path.join(self.dir, "media", "sample_b.mp4"), big)
        code, r = self.s.call("/api/link_media", "POST", {"path": big})
        self.assertEqual(code, 200, r)
        rel = r["path"]
        self.assertTrue(os.path.islink(os.path.join(self.dir, rel)))
        self.assertEqual(os.path.realpath(os.path.join(self.dir, rel)), big)
        item = next(m for m in r["media"] if m["path"] == rel)
        self.assertEqual((item["kind"], item["linked"]), ("video", big))
        # the app reads it through the link (probe, a frame), and a title can use it
        code, info = self.s.call("/api/probe?path=" + urllib.parse.quote(rel))
        self.assertEqual(code, 200, info)
        self.assertGreater(info["duration"], 1)
        data = json.load(open(self.path, encoding="utf-8"))
        data["titles"][1]["source"] = rel
        self.assertTrue(self.s.app.check(data)["valid"])
        # the file chooser shows the recordings; linking the file again uses
        # its link (DECISIONS §208; it made a second link before)
        code, d = self.s.call("/api/dirs?path=" + urllib.parse.quote(self.elsewhere)
                              + "&files=media")
        self.assertEqual([f["name"] for f in d["files"]], ["Recital 2026.mp4"])
        self.assertEqual(self.s.call("/api/link_media", "POST", {"path": big})[1]["path"], rel)
        for bad in ("relative.mp4", os.path.join(self.elsewhere, "none.mp4")):
            self.assertNotEqual(self.s.call("/api/link_media", "POST", {"path": bad})[0], 200)
        # a link elsewhere in the project to outside it is still refused
        os.symlink(big, os.path.join(self.elsewhere, "loop.mp4"))
        self.assertEqual(self.s.call("/api/probe?path=../" + os.path.basename(self.elsewhere)
                                     + "/loop.mp4")[0], 403)

    def test_output_folder(self):
        self.assertEqual(self.s.app.output_dir(), os.path.join(self.dir, "output"))
        data = json.load(open(self.path, encoding="utf-8"))
        data["disc"]["output_folder"] = self.elsewhere
        self.assertEqual(self.s.call("/api/project", "PUT", {"project": data})[0], 200)
        self.assertEqual(self.s.app.output_dir(), self.elsewhere)
        data["disc"]["output_folder"] = "builds/2026"
        self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(self.s.app.output_dir(), os.path.join(self.dir, "builds", "2026"))
        # a build goes there (the web version: no disc tools needed)
        data["disc"]["output_folder"] = self.elsewhere
        data["menus"] = []
        data["disc"].pop("first_play", None)
        for t in data["titles"]:
            t["end_action"] = "stop"
            t.pop("auto_chapter_menu", None)
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)
        code, r = self.s.call("/api/build", "POST", {"format": "mp4", "fast": True,
                                                      "joined": True})
        self.assertEqual(code, 200, r)
        r = self.finish(r["job"], 1200)
        self.assertTrue(r["ok"], [e for e in r["events"] if e.get("event") == "error"])
        self.assertTrue(os.path.isfile(os.path.join(self.elsewhere, "SAMPLE_DISC.mp4")))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "output", "SAMPLE_DISC.mp4")))
        code, r = self.s.call("/api/reveal", "POST",
                              {"path": os.path.join(self.elsewhere, "SAMPLE_DISC.mp4")})
        self.assertEqual(code, 200, r)

    def test_burn_speed_reaches_the_burner(self):
        seen = []
        iso = os.path.join(self.dir, "output", "x.iso")
        os.makedirs(os.path.dirname(iso), exist_ok=True)
        small_image(iso)
        with mock.patch.object(burn, "burn", lambda *a, **k: seen.append(k) or {"burned": iso}):
            code, r = self.s.call("/api/burn_image", "POST", {"path": "output/x.iso",
                                                              "speed": "max"})
            self.assertEqual(code, 200, r)
            self.finish(r["job"], 100)
            code, r = self.s.call("/api/burn_image", "POST", {"path": "output/x.iso",
                                                              "speed": "0"})   # (§315: 99 is taken now)
            self.assertEqual((code, r["code"]), (422, "burn_speed"), r)
        self.assertEqual(seen[0]["speed"], "max")


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestMediaApp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-media-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def until(self, page, test, what):
        for _ in range(150):
            if test(self.project()):
                return
            page.wait_for_timeout(100)
        raise AssertionError(f"{what}: {json.dumps(self.project())[:2000]}")

    def test_fields(self):
        before = copy.deepcopy(self.project())
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
            page.locator("#ti-delay").wait_for()
            self.assertIn("音声のずれ", page.inner_text("#inspector"))
            self.assertTrue(page.is_checked("#ti-tonemap"))
            page.fill("#ti-delay", "3000")
            page.press("#ti-delay", "Tab")
            # (any whole number of ms since §316; it was brought to 2000)
            self.until(page, lambda d: d["titles"][0]["audio"].get("delay_ms") == 3000, "delay")
            page.fill("#ti-gain", "4.5")
            page.press("#ti-gain", "Tab")
            self.until(page, lambda d: d["titles"][0]["audio"].get("gain_db") == 4.5, "gain")
            page.select_option("#ti-loud", "-23")
            self.until(page, lambda d: d["titles"][0]["audio"].get("loudness") == -23, "loud")
            page.uncheck("#ti-tonemap")
            self.until(page, lambda d: d["titles"][0].get("tone_map") is False, "tone map")
            self.assertTrue(self.s.app.check(self.project())["valid"])
            # back to the defaults: no key is left
            page.fill("#ti-delay", "")
            page.press("#ti-delay", "Tab")
            page.fill("#ti-gain", "0")
            page.press("#ti-gain", "Tab")
            page.select_option("#ti-loud", "__none__")
            page.check("#ti-tonemap")
            self.until(page, lambda d: d["titles"] == before["titles"], "title as before")
            # the disc: the output folder and the burn speed
            page.click(".nav-item[data-view=disc]")
            sel = "#inspector [data-k=output_folder]"
            page.locator(sel).wait_for()
            page.fill(sel, "builds")
            page.press(sel, "Tab")
            self.until(page, lambda d: d["disc"].get("output_folder") == "builds", "folder")
            page.select_option("#inspector [data-k=burn_speed]", "4")
            self.until(page, lambda d: d["disc"].get("burn_speed") == 4, "speed")
            # Build: the same two, and MP4
            page.locator("[data-lt=build]").click()
            page.locator("#sidebar #outfolder").wait_for()
            self.assertEqual(page.input_value("#sidebar #outfolder"), "builds")
            # (the app answers with the real path: a Mac's temporary folder is a link)
            self.assertIn(os.path.join(os.path.realpath(self.dir), "builds").replace(os.sep, "/"),
                          page.inner_text("#sidebar #outpath"))
            page.check("#sidebar input[name=kind][value=disc]")
            page.locator("#sidebar #burnspeed").wait_for()
            page.select_option("#sidebar #burnspeed", "max")
            self.until(page, lambda d: d["disc"].get("burn_speed") == "max", "speed max")
            page.select_option("#sidebar #burnspeed", "__none__")
            page.fill("#sidebar #outfolder", "")
            page.press("#sidebar #outfolder", "Tab")
            self.until(page, lambda d: d["disc"] == before["disc"], "disc as before")
            page.select_option("#sidebar #bformat", "mp4")
            page.locator("#sidebar input[name=mp4kind][value=joined]").wait_for()
            self.assertIn("共有用 MP4", page.inner_text("#sidebar"))
            self.assertEqual(errors, [])
            browser.close()
