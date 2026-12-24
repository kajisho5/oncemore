"""Music under a title that steps back for a voice, voices, less noise, fades (2.0, DECISIONS §493): what is heard and
seen on the made disc, web version and MP4, and what the app plays of it."""

import array
import glob
import json
import math
import os
import re
import shutil
import subprocess
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

from oncemore import tools

from . import test_2_encode
from .engine20 import ROOT, Case, main

HZ = 48000
WHITE = ("-vf", "lutyuv=y=235:u=128:v=128")


def tone(x, hz, a, b):
    """The level of a tone in x (mono, 48 kHz) from a to b seconds, in dB: a full-scale sine is 0."""
    part = x[round(a * HZ):round(b * HZ)]
    w = 2 * math.pi * hz / HZ
    c, s1, s2 = 2 * math.cos(w), 0.0, 0.0
    for v in part:
        s1, s2 = v + c * s1 - s2, s1
    power = s1 * s1 + s2 * s2 - c * s1 * s2
    return 10 * math.log10(max(1e-14, power) * 4 / len(part) ** 2)


def loud(x, a, b):
    """The RMS level from a to b seconds in dB (full scale: 0)."""
    part = x[round(a * HZ):round(b * HZ)]
    return 10 * math.log10(sum(v * v for v in part) / len(part) + 1e-14)


def begins(x, hz, near, level):
    """When a tone is first at `level` dB or more, looked for around `near` in steps of 1 ms."""
    t = near - 0.3
    while t < near + 0.3:
        if tone(x, hz, t, t + 0.01) >= level:
            return t + 0.005
        t += 0.001
    return None


class Sounds(Case):
    def sine(self, path, hz, seconds, gain=0.25, rate=48000, codec=("-c:a", "pcm_s16le")):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.ffmpeg("-f", "lavfi", "-i", f"aevalsrc=exprs='{gain}*sin(2*PI*{hz}*t)':s={rate}:d={seconds}", *codec, path)
        return path

    def hear(self, path, track=0):
        """The sound of a file or a made folder, mono at 48 kHz, as floats."""
        if os.path.isdir(path):
            found = sorted(glob.glob(os.path.join(path, "**", "VTS_01_[1-9].VOB"), recursive=True)) or [self.picture(path)]
            path = "concat:" + "|".join(found) if found[0].endswith("VOB") else found[0]
        raw = self.ffmpeg("-i", path, "-map", f"0:a:{track}", "-af", "pan=mono|c0=0.5*c0+0.5*c1", "-ar", HZ, "-f", "f32le", "-")
        x = array.array("f")
        x.frombytes(raw)
        return x

    def picture(self, out):
        """The title's stream on a made disc: the first VOB or .m2ts."""
        return (glob.glob(os.path.join(out, "**", "VTS_01_1.VOB"), recursive=True)
                or sorted(glob.glob(os.path.join(out, "**", "*.m2ts"), recursive=True)))[0]

    def kept(self, what):
        """What the engine kept of sounds (the cache folder of this test's own)."""
        return sorted(glob.glob(os.path.join(self.home()["ONCEMORE_CACHE"], "*", "sound", what)))

    def show(self, seconds=8, own="sine=frequency=300", title=None, audio=None, disc=None, **video):
        """A project of one title and its folder; the title's own sound a quiet tone of 300 Hz."""
        d = self.folder()
        self.video(os.path.join(d, "media", "film.mp4"), seconds, "320x180", "30000/1001", sound=own, **video)
        p = {"version": 1, "disc": {"label": "SOUND", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1", **(disc or {})},
             "titles": [{"id": "t1", "source": "media/film.mp4", **(title or {}), "audio": audio or {}}], "menus": []}
        self.write(d, p)
        return d, p

    def made(self, d, *more, **env):
        """The folder a build of the project made."""
        out = self.folder()
        self.cli("build", d, "-o", os.path.join(out, "disc"), *more, **env)
        return os.path.join(out, "disc")


    def serve(self, folder):
        """The app on the folder, with the cache the command line of this test has."""
        with mock.patch.dict(os.environ, {"ONCEMORE_CACHE": self.home()["ONCEMORE_CACHE"]}):
            return super().serve(folder)


class Keys(Sounds):
    def test_the_readme_has_them(self):
        """Its tables name the keys of a song and of a voice that the schema has, and no other."""
        with open(os.path.join(ROOT, "oncemore", "project.schema.json"), encoding="utf-8") as f:
            sound = json.load(f)["$defs"]["title"]["properties"]["audio"]["properties"]
        for name in ("README.md", "README.ja.md"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                text = f.read()
            for k in ("music", "voice"):
                with self.subTest(name, k=k):
                    row = next(x for x in text.splitlines() if x.startswith(f"| `audio.{k}[]` |"))
                    self.assertEqual(set(re.search(r"`\{(.*?)\}`", row).group(1).split(", ")), set(sound[k]["items"]["properties"]))

    def test_python_refuses_each(self):
        keys = {"own_db": -3, "denoise_db": 12, "speech": [[1, 2]], "music": [{"file": "media/a.wav"}],
                "voice": [{"file": "media/a.wav"}], "mix_tracks": [1]}
        base = {"version": 1, "disc": {"label": "S", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t"}, "menus": []}
        for k, v in keys.items():
            with self.subTest(k):
                self.python_refuses({**base, "titles": [{"id": "t", "source": "a.mp4", "audio": {k: v}}]}, f"titles[0].audio.{k}")
        self.python_refuses({**base, "titles": [{"id": "t", "source": "a.mp4", "fade": {"in": 1}}]}, "titles[0].fade")

    def problems(self, d):
        r = self.cli("validate", d, "--json", ok=None)
        last = json.loads([x for x in r.stdout.splitlines() if x.startswith("{")][-1])
        return r.returncode, last

    def test_a_picture_used_as_it_is_fades_on_a_blu_ray(self):
        """There it is encoded for the fade, and Check says so; on a DVD it is an error (below)."""
        d, p = self.show(4, title={"fade": {"in": 1}, "transcode": False}, disc={"format": "bluray"})
        code, r = self.problems(d)
        self.assertEqual(code, 0, r)
        self.assertIn("it fades in or out", json.dumps(r))

    def test_what_is_wrong_is_said(self):
        d, p = self.show(4)
        self.sine(os.path.join(d, "media", "song.wav"), 440, 2)
        self.video(os.path.join(d, "media", "mute.mp4"), 1, sound=None)
        song = {"file": "media/song.wav"}
        for title, audio, code in [
                ({}, {"music": [{**song, "start": 3, "end": 2}]}, "piece_order"),
                ({}, {"voice": [{**song, "from": 1, "to": 1}]}, "piece_order"),
                ({}, {"music": [song], "mix_tracks": [2]}, "mix_track_none"),
                ({}, {"music": [song], "passthrough": True}, "mix_copied"),
                ({"fade": {"in": 1, "what": "sound"}}, {"passthrough": True}, "mix_copied"),
                ({"fade": {"in": 1}, "transcode": False}, {}, "fade_copied"),
                ({}, {"voice": [{"file": "media/mute.mp4"}]}, "piece_no_sound"),
                ({}, {"music": [{"file": "media/gone.wav"}]}, "file_not_found")]:
            with self.subTest(code, title=title, audio=audio):
                p["titles"][0] = {"id": "t1", "source": "media/film.mp4", **title, "audio": audio}
                self.write(d, p)
                rc, last = self.problems(d)
                self.assertNotEqual(rc, 0)
                self.assertIn(code, json.dumps(last))

    def test_what_is_odd_is_told(self):
        d, p = self.show(4)
        self.sine(os.path.join(d, "media", "song.wav"), 440, 2)
        song = {"file": "media/song.wav"}
        p["titles"][0].update(fade={"in": 3, "out": 3}, audio={"denoise_db": 40, "music": [
            {**song, "start": 5}, {**song, "start": 0, "end": 3.5}], "voice": [{**song, "start": 3}]})
        self.write(d, p)
        rc, last = self.problems(d)
        self.assertEqual(rc, 0, last)
        text = json.dumps(last)
        for code in ("fades_long", "denoise_strong", "piece_outside", "song_short", "piece_cut"):
            self.assertIn(code, text)


class Heard(Sounds):
    """A song of 440 Hz, a voice of 1000 Hz, the title's own 300 Hz: each where it was put, on everything made."""

    def scene(self, **title):
        d, p = self.show(9, title=title, audio={
            "own_db": -6, "speech": [[4, 5]],
            "music": [{"file": "media/song.m4a", "start": 1, "end": 8.5, "volume_db": -6, "duck_db": 12, "fade_in": 1, "fade_out": 0.5}],
            "voice": [{"file": "media/voice.wav", "start": 6, "from": 0.5, "to": 1.5, "duck_db": 9}]})
        self.sine(os.path.join(d, "media", "song.m4a"), 440, 10, codec=("-c:a", "aac", "-b:a", "192k"))
        self.sine(os.path.join(d, "media", "voice.wav"), 1000, 2)
        return d, p

    def check(self, x, at=0.0):
        """`at`: how much of the title was cut off its start."""
        t = lambda hz, a, b: tone(x, hz, a - at, b - at)
        # the voice where it was put (half its level: 5 ms into the 10 ms it comes in, and AC-3 begins 5 ms late), at its own level (mono in both sides of a stereo: 3 dB less in each)
        self.assertAlmostEqual(begins(x, 1000, 6.0 - at, -21.5), 6.0 - at, delta=0.012)
        self.assertAlmostEqual(t(1000, 6.2, 6.8), -15.05, delta=0.7)
        self.assertLess(t(1000, 7.1, 7.9), -60)
        # the own sound: 6 dB lower, 9 more under the voice, back a second after it
        own = t(300, 2.0, 2.9)
        self.assertAlmostEqual(own, -21.07 - 6, delta=0.5)
        self.assertAlmostEqual(t(300, 6.1, 6.9), own - 9, delta=0.5)
        self.assertAlmostEqual(t(300, 7.9, 8.4), own, delta=0.5)
        # the song: it comes in, is whole, is down by 12 when somebody speaks, is back 0.8 s later, goes out
        whole = t(440, 2.2, 3.6)
        self.assertAlmostEqual(whole, -15.05 - 6, delta=0.7)
        self.assertLess(t(440, 1.0, 1.1), whole - 15)
        for a, b in ((4.0, 5.0), (6.0, 7.0)):
            self.assertAlmostEqual(t(440, a, b), whole - 12, delta=0.5)
        self.assertAlmostEqual(t(440, 7.82, 7.95), whole, delta=1.0)
        self.assertLess(t(440, 8.42, 8.5), whole - 15)
        self.assertLess(t(440, 8.6, 8.8), -60)

    def test_on_a_dvd(self):
        self.check(self.hear(self.made(self.scene()[0], "--fast")))

    def test_on_a_bluray(self):
        self.check(self.hear(self.made(self.scene()[0], "--format", "bluray", "--fast")))

    def test_on_the_web(self):
        d, _ = self.scene()
        out = self.made(d, "--format", "web", "--fast")
        self.check(self.hear(glob.glob(os.path.join(out, "**", "*.mp4"), recursive=True)[0]))

    def test_trimmed(self):
        """A title from 1.5 s on: what lies on it stays where it was on the recording, the song's beginning is skipped."""
        x = self.hear(self.made(self.scene(**{"in": 1.5, "out": 8.9})[0]))
        self.check_trimmed(x)

    def check_trimmed(self, x):
        self.assertAlmostEqual(begins(x, 1000, 4.5, -21.5), 4.5, delta=0.012)
        self.assertAlmostEqual(tone(x, 440, 2.5, 3.5), tone(x, 440, 0.7, 2.1) - 12, delta=0.5)
        self.assertLess(tone(x, 440, 7.1, 7.3), -60)

    def test_joined_clips(self):
        d, p = self.scene()
        t = p["titles"][0]
        del t["source"]
        t["clips"] = [{"source": "media/film.mp4", "in": 0, "out": 5}, {"source": "media/film.mp4", "in": 1, "out": 5}]
        self.write(d, p)
        self.check(self.hear(self.made(d)))

    def test_only_the_ticked_tracks(self):
        d, p = self.scene()
        p["titles"][0]["audio_tracks"] = [{"lang": "en"}, {"lang": "fr"}, {"lang": "ja"}]
        p["titles"][0]["audio"]["mix_tracks"] = [1, 3]
        self.write(d, p)
        out = self.made(d)
        self.check(self.hear(out))
        self.check(self.hear(out, 2))
        x = self.hear(out, 1)
        self.assertLess(max(tone(x, 440, 2, 3), tone(x, 1000, 6.2, 6.8)), -60)
        self.assertAlmostEqual(tone(x, 300, 6.1, 6.9), tone(x, 300, 2, 2.9), delta=0.2)

    def test_muted_and_without_sound(self):
        """Its own sound muted, and a recording that has none: the music is the sound."""
        for own, more in (("sine=frequency=300", {"own_db": None}), (None, {})):
            with self.subTest(own):
                d, _ = self.show(4, own, audio={"music": [{"file": "media/song.wav", "start": 1}], **more})
                self.sine(os.path.join(d, "media", "song.wav"), 440, 6)
                x = self.hear(self.made(d))
                self.assertLess(tone(x, 300, 1, 3), -60)
                self.assertLess(loud(x, 0.1, 0.9), -60)
                self.assertAlmostEqual(tone(x, 440, 1.2, 3.8), -15.05, delta=0.5)


class Loudness(Sounds):
    def lufs(self, path):
        r = subprocess.run([tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-i", path, "-map", "0:a:0", "-af", "ebur128=peak=true",
                            "-f", "null", "-"], capture_output=True, text=True)
        end = r.stderr[r.stderr.rindex("Summary"):]
        return float(end.split("I:")[1].split()[0]), float(end.split("Peak:")[1].split()[0])

    def vob(self, out):
        return glob.glob(os.path.join(out, "**", "VTS_01_1.VOB"), recursive=True)[0]

    def test_of_the_mix(self):
        d, _ = self.show(12, audio={"loudness": -23, "speech": [], "music": [{"file": "media/song.wav", "volume_db": 6}],
                                    "voice": [{"file": "media/song.wav", "start": 3, "to": 4}]},
                         title={"fade": {"in": 0.5, "out": 0.5}})
        self.sine(os.path.join(d, "media", "song.wav"), 440, 12)
        self.assertAlmostEqual(self.lufs(self.vob(self.made(d)))[0], -23, delta=1)

    def test_two_loud_sounds_stay_under_full_scale(self):
        d, _ = self.show(4, "aevalsrc=exprs=0.95*sin(2*PI*300*t):s=48000", audio={"music": [{"file": "media/song.wav"}]})
        self.sine(os.path.join(d, "media", "song.wav"), 440, 6, 0.95)
        self.assertLess(self.lufs(self.vob(self.made(d)))[1], -1)

    def test_asked_once(self):
        """Two builds, the second with another fade: speech is looked for and the loudness measured only by the first."""
        d, p = self.show(6, audio={"loudness": -20, "music": [{"file": "media/song.wav", "duck_db": 12}]})
        self.sine(os.path.join(d, "media", "song.wav"), 440, 6)
        self.made(d)
        kept = self.kept("*.json")
        self.assertEqual([os.path.basename(k).split("-")[0] for k in kept], ["loudness", "speech"])
        for k in kept:                           # (what is read from them is what the second build uses)
            v = json.load(open(k))
            if "places" in v:
                v["places"] = [[2, 3]]
            json.dump(v, open(k, "w"))
        when = [os.stat(k).st_mtime_ns for k in kept if "speech" in k]
        p["titles"][0]["fade"] = {"out": 1}
        self.write(d, p)
        x = self.hear(self.made(d))
        self.assertAlmostEqual(tone(x, 440, 2.0, 3.0), tone(x, 440, 0.2, 1.6) - 12, delta=0.7)
        self.assertEqual(when, [os.stat(k).st_mtime_ns for k in kept if "speech" in k])


class Repeats(Sounds):
    def test_is_exact(self):
        """A song of 1 s with a whole number of waves, five rounds and more from an AAC file: no step where they meet."""
        d, _ = self.show(8, None, audio={"music": [{"file": "media/song.m4a", "from": 0.5, "to": 1.5, "repeat": True, "start": 0.5}]},
                         disc={"format": "bluray"})
        d_audio = os.path.join(d, "media", "song.m4a")
        self.sine(d_audio, 440, 3, codec=("-c:a", "aac", "-b:a", "256k"))
        p = self.read(d)
        p["titles"][0]["audio"].update(codec="lpcm", dither="none")
        self.write(d, p)
        x = self.hear(self.made(d, "--fast"))
        self.assertGreater(len(x), 7.5 * HZ)
        a, b = round(0.6 * HZ), round(7.8 * HZ)
        top = max(abs(v) for v in x[a:b])
        c = 2 * math.cos(2 * math.pi * 440 / HZ)     # (a sine is told by the two values before it)
        off = max(abs(x[i] - c * x[i - 1] + x[i - 2]) for i in range(a, b))
        self.assertGreater(top, 0.1)
        self.assertLess(off, top * 0.02)


class Speech(Sounds):
    def say(self, path, words="The quick brown fox jumps over the lazy dog. She sells sea shells by the sea shore."):
        if b"flite" in self.ffmpeg("-filters"):
            self.ffmpeg("-f", "lavfi", "-i", f"flite=text='{words}':voice=slt", "-ar", HZ, "-ac", 1, path)
        elif shutil.which("say"):            # (a Mac's own voice, as loud as the other: Homebrew's ffmpeg has no flite)
            subprocess.run(["say", "-o", path + ".aiff", words], check=True, timeout=120)
            self.ffmpeg("-i", path + ".aiff", "-af", "loudnorm=I=-17", "-ar", HZ, "-ac", 1, path)
        else:
            self.skipTest("needs ffmpeg with flite, or a Mac's say")
        return path

    def test_found_and_music_steps_back(self):
        """Wind, a held chord at 4 to 7 s, two sentences at 10 s: the sentences are speech, the chord is not."""
        d, p = self.show(18, None, audio={"music": [{"file": "media/song.wav", "volume_db": -12, "duck_db": 12}]})
        self.say(os.path.join(d, "said.wav"))
        self.ffmpeg("-i", os.path.join(d, "media", "film.mp4"), "-i", os.path.join(d, "said.wav"), "-f", "lavfi", "-i",
                    "anoisesrc=color=brown:amplitude=0.02:duration=18:seed=1", "-f", "lavfi", "-i",
                    "aevalsrc=exprs='0.1*(sin(2*PI*330*t)+sin(2*PI*660*t)+sin(2*PI*990*t))':s=48000:d=3", "-filter_complex",
                    "[1]adelay=10000:all=1[s];[3]adelay=4000:all=1[c];[2][s][c]amix=inputs=3:normalize=0:duration=first[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", os.path.join(d, "media", "talk.mp4"))
        p["titles"][0]["source"] = "media/talk.mp4"
        self.write(d, p)
        self.sine(os.path.join(d, "media", "song.wav"), 2500, 20)
        x = self.hear(self.made(d))
        places = json.load(open(self.kept("speech-*.json")[0]))["places"]
        self.assertAlmostEqual(places[0][0], 10.0, delta=0.4)
        self.assertGreater(places[-1][1], 13)
        level = tone(x, 2500, 1, 3)
        self.assertAlmostEqual(tone(x, 2500, 4.5, 6.5), level, delta=0.7)
        self.assertAlmostEqual(tone(x, 2500, 11, 12), level - 12, delta=1.5)


class LessNoise(Sounds):
    def test_in_step_and_quieter(self):
        """A click stays where it was, from sound at 44.1 and at 48 kHz, and the hiss is 6 dB lower at least."""
        for rate in (44100, 48000):
            with self.subTest(rate):
                hiss = f"aevalsrc=exprs='0.02*(random(0)-0.5)+if(between(t,3,3.002),0.8,0)':s={rate}"
                levels = []
                for db in (0, 12):
                    d, _ = self.show(5, hiss, audio={"denoise_db": db})
                    x = self.hear(self.made(d))
                    at = max(range(len(x)), key=lambda i: abs(x[i])) / HZ
                    self.assertAlmostEqual(at, 3.001, delta=0.012)
                    levels.append(loud(x, 1.5, 2.5))
                self.assertLess(levels[1], levels[0] - 6)

    def test_the_end_is_kept(self):
        """What a filter holds back is asked for: a click 12 ms before the end is there."""
        d, p = self.show(3, "aevalsrc=exprs='if(between(n,143400,143447),0.7,0)':s=48000", disc={"format": "bluray"},
                         audio={"codec": "lpcm", "denoise_db": 6})
        x = self.hear(self.made(d, "--fast"))
        self.assertGreater(max(abs(v) for v in x[143000:]), 0.2)


class OfOneClip(Sounds):
    def test_volume_mute_and_a_place_of_its_own(self):
        """Joined clips: one louder, one not heard, and a place where the song steps back as far as is said there."""
        d, p = self.show(3, disc={"format": "bluray"}, audio={
            "codec": "lpcm", "speech": [[1, 2, 20], [7, 8]], "music": [{"file": "media/song.wav", "duck_db": 6}]})
        self.sine(os.path.join(d, "media", "song.wav"), 440, 12)
        del p["titles"][0]["source"]
        p["titles"][0]["clips"] = [{"source": "media/film.mp4"}, {"source": "media/film.mp4", "own_db": 6}, {"source": "media/film.mp4", "own_db": None}]
        self.write(d, p)
        x = self.hear(self.made(d, "--fast"))
        one, two, three = (tone(x, 300, a, a + 1) for a in (1, 4, 7))
        self.assertAlmostEqual(two - one, 6, delta=0.1)
        self.assertLess(three, -70)
        still = tone(x, 440, 4, 5)
        self.assertAlmostEqual(tone(x, 440, 1.1, 1.9) - still, -20, delta=0.2)
        self.assertAlmostEqual(tone(x, 440, 7.1, 7.9) - still, -6, delta=0.2)

    def test_less_noise_for_one(self):
        """A hiss in both clips; less of it only where it is asked for, and the title's elsewhere when it is not."""
        d, p = self.show(6, "anoisesrc=color=white:amplitude=0.02:sample_rate=48000:seed=1", disc={"format": "bluray"}, audio={"codec": "lpcm"})
        del p["titles"][0]["source"]
        p["titles"][0]["clips"] = [{"source": "media/film.mp4"}, {"source": "media/film.mp4", "denoise_db": 12}]
        self.write(d, p)
        x = self.hear(self.made(d, "--fast"))
        self.assertLess(loud(x, 8, 11), loud(x, 2, 5) - 8)
        p["titles"][0]["audio"]["denoise_db"] = 12
        p["titles"][0]["clips"][1]["denoise_db"] = 0
        self.write(d, p)
        x = self.hear(self.made(d, "--fast"))
        self.assertLess(loud(x, 2, 5), loud(x, 8, 11) - 8)


class Fades(Sounds):
    def lumas(self, path):
        """The mean brightness of each picture."""
        raw = self.ffmpeg("-i", path, "-map", "0:v:0", "-vf", "scale=16:16:flags=area,format=gray", "-fps_mode", "passthrough",
                          "-f", "rawvideo", "-")
        return [sum(raw[i:i + 256]) / 256 for i in range(0, len(raw), 256)]

    def fades(self, y):
        """gray is 0 on black (Y 16) and white is 255: black on the first and the last picture, half way in between."""
        # (a Blu-ray's fast encoder rounds black to 3 or 4 of 255)
        self.assertLess(max(y[0], y[-1]), 5, (y[:3], y[-3:]))
        self.assertGreater(min(y[len(y) // 2 - 5:len(y) // 2 + 5]), 200)
        self.assertGreater(y[-6], 10)
        self.assertGreater(y[6], 10)

    def test_black_at_both_ends(self):
        film = dict(extra=WHITE, title={"fade": {"in": 1, "out": 1}})
        for what, more, args in (("dvd", {}, ()), ("bluray", {}, ("--format", "bluray", "--fast"))):
            with self.subTest(what):
                d, _ = self.show(4, **film, **more)
                self.fades(self.lumas(self.picture(self.made(d, *args))))

    def test_half_a_second_at_25(self):
        """Half a second is twelve and a half pictures there: the last picture is black all the same."""
        d, p = self.show(3, title={"fade": {"in": 0.5, "out": 0.5}}, disc={"standard": "PAL"})
        for name, seconds in (("a.mp4", 1.8), ("b.mp4", 1.81)):
            with self.subTest(seconds):
                self.ffmpeg("-f", "lavfi", "-i", f"color=c=white:s=640x360:r=25:d={seconds}", "-f", "lavfi", "-i", f"sine=duration={seconds}",
                            "-c:v", "libx264", "-c:a", "aac", "-shortest", os.path.join(d, "media", name))
                p["titles"][0]["source"] = f"media/{name}"
                self.write(d, p)
                y = self.lumas(self.picture(self.made(d)))
                self.assertLess(max(y[0], y[-1]), 5, y[-4:])                 # (one step short of black would be 20)
                self.assertGreater(max(y), 200)

    def video24(self, d, name, vf, rate):
        self.ffmpeg("-f", "lavfi", "-i", f"color=c=white:s=720x480:r={rate}:d=4", "-f", "lavfi", "-i", "sine=duration=4", *vf,
                    os.path.join(d, "media", name))

    def test_black_interlaced_and_film(self):
        inter = ("-vf", "setfield=tff", "-flags", "+ilme+ildct", "-c:v", "mpeg2video", "-b:v", "3M", "-c:a", "ac3")
        for name, vf, rate in (("i.mpg", inter, "30000/1001"), ("f.mp4", ("-c:v", "libx264", "-c:a", "aac"), "24000/1001")):
            with self.subTest(name):
                d, p = self.show(1, title={"fade": {"in": 1, "out": 1}})
                self.video24(d, name, vf, rate)
                p["titles"][0]["source"] = f"media/{name}"
                self.write(d, p)
                self.fades(self.lumas(self.picture(self.made(d))))

    def test_a_text_goes_dark_too(self):
        """Joined clips, interlaced, a text over them: the fade is the last of all (REVIEW C1)."""
        d, p = self.show(4)
        for name, hz in (("one.mpg", 300), ("two.mpg", 400)):
            self.ffmpeg("-f", "lavfi", "-i", "color=c=gray:size=720x480:rate=60000/1001", "-f", "lavfi", "-i", f"sine=frequency={hz}", "-t", "4", "-vf", "interlace=scan=tff,setfield=tff",
                        "-c:v", "mpeg2video", "-flags", "+ildct+ilme", "-q:v", "3", "-c:a", "mp2", os.path.join(d, "media", name))
        t = p["titles"][0]
        del t["source"]
        t.update(clips=[{"source": "media/one.mpg"}, {"source": "media/two.mpg", "transition": "fade", "transition_duration": 1}], fade={"in": 1, "out": 1},
                 overlays=[{"text": "WORDS", "x": 100, "y": 200, "size": 80, "color": "#FFFFFF"}])
        self.write(d, p)
        out = self.made(d, "--fast")
        raw = self.ffmpeg("-i", self.picture(out), "-vf", "crop=600:200:60:160,format=gray", "-f", "rawvideo", "-")
        most = [max(raw[i:i + 120000]) for i in range(0, len(raw) - 119999, 120000)]
        self.assertAlmostEqual(len(most), 240, delta=2)
        self.assertLessEqual(max(most[0], most[-1]), 24, "the text or the picture is seen in the black")
        self.assertGreaterEqual(min(most[45:195]), 200, "the text is not seen")
        self.assertTrue(60 < most[-15] < 200, most[-30:])

    def test_joined_clips_and_what(self):
        """Sound only: the picture stays; joined clips fade at the title's ends, not where they meet."""
        d, p = self.show(3, extra=WHITE)
        t = p["titles"][0]
        del t["source"]
        t.update(clips=[{"source": "media/film.mp4"}, {"source": "media/film.mp4"}], fade={"in": 1, "out": 1})
        self.write(d, p)
        out = self.picture(self.made(d))
        self.fades(self.lumas(out))
        x = self.hear(out)
        self.assertAlmostEqual(tone(x, 300, 0.45, 0.55), tone(x, 300, 2, 4) - 6, delta=1)
        self.assertLess(loud(x, 5.95, 6.0), -40)
        t["fade"]["what"] = "sound"
        self.write(d, p)
        out = self.picture(self.made(d))
        self.assertGreater(min(self.lumas(out)), 200)
        self.assertLess(tone(self.hear(out), 300, 0.05, 0.15), -30)


def fetch(server, url, body=None, headers=None, method=None, raw=False):
    """An answer of the app: (status, headers, bytes or what the JSON says)."""
    if body is not None and not isinstance(body, bytes):
        body = json.dumps(body).encode()
    r = urllib.request.Request(server.base + url, body, {"X-Oncemore-Token": server.app.token, "Content-Type": "application/json", **(headers or {})},
                               method=method)
    try:
        with urllib.request.urlopen(r, timeout=120) as a:
            got, status, head = a.read(), a.status, a.headers
    except urllib.error.HTTPError as e:
        got, status, head = e.read(), e.code, e.headers
    return status, head, got if raw else json.loads(got or b"null")


class Moved(Sounds):
    """`audio.delay_ms` of a title made of cut clips: each clip has the sound that belongs to its picture (§558)."""

    def film(self, clips, delay, audio=None):
        """A recording whose tone says the second it was recorded in (300 Hz in the first, 400 in the next, …), cut."""
        d, p = self.show(10, own="aevalsrc=exprs='0.25*sin(2*PI*(300+100*floor(t))*t)':s=48000")
        t = p["titles"][0]
        del t["source"]
        t["clips"] = [{"source": "media/film.mp4", "in": a, "out": b} for a, b in clips]
        t["audio"] = {"delay_ms": delay, **(audio or {})}
        self.write(d, p)
        return d, p

    def second(self, x, at):
        """Which second of the recording is heard at `at` (None: silence)."""
        level, hz = max((tone(x, 300 + 100 * k, at, at + 0.1), k) for k in range(10))
        return hz if level > -40 else None

    def check(self, x, want, more=0.0):
        self.assertEqual({at: self.second(x, at + more) for at in want}, want)

    def test_a_cut_beginning(self):
        """What was recorded before the cut is heard, not half a second of silence."""
        x = self.hear(self.made(self.film([(2, 6)], 500)[0], "--fast"))
        self.check(x, {0.1: 1, 0.3: 1, 0.7: 2, 1.3: 2, 1.7: 3, 3.7: 5})

    def test_joined(self):
        """At a join the clip before does not go on under the next one's picture."""
        x = self.hear(self.made(self.film([(2, 4), (6, 8)], 500)[0], "--fast"))
        self.check(x, {0.2: 1, 1.0: 2, 1.7: 3, 2.2: 5, 2.7: 6, 3.7: 7})

    def test_earlier(self):
        """The other way: the end has the sound recorded after the cut."""
        x = self.hear(self.made(self.film([(2, 4), (6, 8)], -500)[0], "--format", "bluray", "--fast"))
        self.check(x, {0.2: 2, 0.7: 3, 1.7: 4, 2.2: 6, 2.7: 7, 3.7: 8})

    def test_before_the_recording(self):
        """Silence only for what was never recorded."""
        x = self.hear(self.made(self.film([(0.2, 3)], 500)[0], "--fast"))
        self.check(x, {0.1: None, 0.4: 0, 1.1: 0, 1.4: 1})
        x = self.hear(self.made(self.film([(1, 3)], 60000)[0], "--fast"))
        self.assertLess(loud(x, 0.2, 1.8), -60)

    def test_a_recording_whose_sound_begins_later(self):
        """Or whose picture does: a cut keeps them together, as the whole recording is (DECISIONS §559)."""
        d, p = self.film([(0, 4)], 0)
        t, film = p["titles"][0], os.path.join(d, "media", "film.mp4")
        for late, clips, want in (
                ("1:a", [(0, 4)], {0.2: None, 0.6: 0, 1.2: 0, 1.7: 1, 3.7: 3}),
                ("1:a", [(1, 3), (0.2, 2)], {0.2: 0, 0.7: 1, 1.7: 2, 2.1: None, 2.5: 0, 3.5: 1}),
                ("0:v", [(0, 3)], {0.2: 0, 0.7: 1, 1.7: 2, 2.8: 3}),
                ("0:v", [(2, 4)], {0.2: 2, 1.2: 3})):
            offset = {"0:v": ["-itsoffset", "0.5", "-i", film, "-i", film], "1:a": ["-i", film, "-itsoffset", "0.5", "-i", film]}[late]
            self.ffmpeg(*offset, "-map", "0:v", "-map", "1:a", "-c", "copy", os.path.join(d, "media", "late.mov"))
            t["clips"] = [{"source": "media/late.mov", "in": a, "out": b} for a, b in clips]
            self.write(d, p)
            with self.subTest(late=late, clips=clips):
                self.check(self.hear(self.made(d, "--fast")), want)

    def test_with_music_and_in_the_app(self):
        d, p = self.film([(2, 4), (6, 8)], 500, {"music": [{"file": "media/song.wav", "volume_db": -20}]})
        self.sine(os.path.join(d, "media", "song.wav"), 2000, 5)
        want = {0.2: 1, 1.0: 2, 1.7: 3, 2.2: 5, 2.7: 6, 3.7: 7}
        x = self.hear(self.made(d, "--fast"))
        self.check(x, want)
        self.assertGreater(tone(x, 2000, 0.2, 0.4), -50)
        s = self.serve(d)
        for start in (0, 1.5, 2.1):
            _, _, r = fetch(s, "/api/sound_preview", {"project": p, "title": "t1", "track": 0, "from": start})
            _, _, wav = fetch(s, f"/api/sound_preview?id={r['id']}", raw=True)
            y = array.array("h")
            y.frombytes(wav[44:len(wav) - len(wav[44:]) % 4])
            y = array.array("f", (v / 32768 for v in y[::2]))
            self.check(y, {at: k for at, k in want.items() if at > start}, -start)


class SoundAlone(Sounds):
    """Only the sound of a title changed: its picture is not made again, and is on the disc as if it had been."""
    SAID = "only the sound changed"

    def packets(self, path):
        """Each packet of the picture: what is in it, and when it is shown, counted from the first sound."""
        r = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_packets", "-show_data_hash", "md5", "-of", "json", path], check=True, capture_output=True, text=True).stdout)
        all_, start = r["packets"], min(float(x["pts_time"]) for x in r["packets"] if x["codec_type"] == "audio")
        return [(x["data_hash"], round(float(x["pts_time"]) - start, 3) if "pts_time" in x else None) for x in all_ if x["codec_type"] == "video"]

    def built(self, d, *more):
        """The made folder, and whether its picture was taken from the one before."""
        out = self.folder()
        r = self.cli("build", d, "-o", os.path.join(out, "disc"), "--fast", "--json", "--verbose", *more)
        return os.path.join(out, "disc"), self.SAID in r.stdout + r.stderr

    def check(self, d, p, start=1.0, end=3.0):
        first, again = self.built(d)
        self.assertFalse(again)
        p["titles"][0]["audio"].update(own_db=-6, denoise_db=0)
        self.write(d, p)
        second, again = self.built(d)
        self.assertTrue(again, "the picture was encoded again")
        whole, again = self.built(d, "--no-cache")
        self.assertFalse(again)
        a, b, c = [self.packets(self.picture(x)) for x in (first, second, whole)]
        self.assertEqual([x[0] for x in a], [x[0] for x in b])
        self.assertEqual(b, c)
        x, y, z = self.hear(first), self.hear(second), self.hear(whole)
        self.assertAlmostEqual(tone(y, 300, start, end) - tone(x, 300, start, end), -6, delta=0.2)
        self.assertAlmostEqual(tone(y, 300, start, end), tone(z, 300, start, end), delta=0.05)
        self.assertAlmostEqual(len(y), len(z), delta=HZ * 0.05)
        return second

    def test_on_a_dvd(self):
        d, p = self.show(6)
        self.check(d, p)
        # a fade of the sound alone is the sound's, one of the picture is not
        p["titles"][0]["fade"] = {"out": 1, "what": "sound"}
        self.write(d, p)
        self.assertTrue(self.built(d)[1])
        p["titles"][0]["fade"] = {"out": 1}
        self.write(d, p)
        self.assertFalse(self.built(d)[1])

    def test_joined_clips(self):
        d, p = self.show(4)
        self.video(os.path.join(d, "media", "two.mp4"), 4, "320x180", "30000/1001", sound="sine=frequency=300")
        del p["titles"][0]["source"]
        p["titles"][0]["clips"] = [{"source": "media/film.mp4", "in": 1}, {"source": "media/two.mp4", "out": 3, "transition": "fade", "transition_duration": 1}]
        self.write(d, p)
        self.check(d, p)

    def test_interlaced(self):
        d, p = self.show(4)
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=size=720x480:rate=60000/1001", "-f", "lavfi", "-i", "sine=frequency=300", "-t", "4", "-vf", "interlace=scan=tff,setfield=tff",
                    "-c:v", "mpeg2video", "-flags", "+ildct+ilme", "-q:v", "3", "-c:a", "mp2", os.path.join(d, "media", "tape.mpg"))
        p["titles"][0]["source"] = "media/tape.mpg"
        self.write(d, p)
        self.check(d, p)

    def test_on_a_blu_ray(self):
        d, p = self.show(4, disc={"format": "bluray"})
        with open(os.path.join(d, "media", "words.srt"), "w", encoding="utf-8") as f:
            f.write("1\n00:00:01,000 --> 00:00:02,000\nHello there\n")
        p["titles"][0]["subtitles"] = [{"file": "media/words.srt", "lang": "en"}]
        self.write(d, p)
        second = self.check(d, p)
        shown = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", self.picture(second)], check=True, capture_output=True, text=True).stdout
        self.assertIn("hdmv_pgs_subtitle", shown)

    def test_a_picture_that_is_gone_is_made_again(self):
        d, p = self.show(4)
        whole = self.packets(self.picture(self.built(d)[0]))
        for path in glob.glob(os.path.join(self.home()["ONCEMORE_CACHE"], "**", "*.mpg"), recursive=True):
            os.truncate(path, 100_000)          # (cut short, as a full disk leaves it)
        p["titles"][0]["audio"] = {"own_db": -6}
        self.write(d, p)
        out, again = self.built(d)
        self.assertFalse(again)
        self.assertEqual(self.packets(self.picture(out)), whole)


class Preview(Sounds):
    """What the app plays of a title is what the disc will have."""

    def part(self, server, p, at, **more):
        status, _, r = fetch(server, "/api/sound_preview", {"project": p, "title": "t1", "track": 0, "from": at, **more})
        self.assertEqual(status, 200, r)
        status, head, wav = fetch(server, f"/api/sound_preview?id={r['id']}", raw=True)
        self.assertEqual((status, len(wav), int(head["Content-Length"])), (200, r["bytes"], r["bytes"]))
        self.assertEqual(wav[:4] + wav[8:12], b"RIFFWAVE")
        x = array.array("h")
        x.frombytes(wav[44:])
        return r, array.array("f", [v / 32768 for v in x[::2]])

    def same(self, x, whole, at, level=-50):
        """x is what `whole` has from `at` on: the difference under `level` dB."""
        n = round(at * HZ)
        y = whole[n:n + len(x)]
        self.assertGreater(len(y), len(x) - HZ // 5)
        keep = len(y) - HZ // 200                      # (a disc's sound ends in whole samples of its codec: half a millisecond of silence)
        off = sum((a - b) ** 2 for a, b in zip(x[:keep], y)) / keep
        self.assertLess(10 * math.log10(off + 1e-14), level)

    def test_is_the_disc(self):
        d, p = self.show(20, title={"fade": {"in": 1, "out": 2}}, disc={"format": "bluray"}, audio={
            "codec": "lpcm", "dither": "none", "denoise_db": 6, "own_db": -3, "delay_ms": 120, "gain_db": 2, "speech": [[13, 15]],
            "music": [{"file": "media/song.m4a", "start": 2, "end": 19, "from": 0.2, "to": 4.9, "repeat": True, "duck_db": 12, "volume_db": -6}],
            "voice": [{"file": "media/song.m4a", "start": 14, "to": 2, "duck_db": 9, "denoise_db": 6}]})
        self.sine(os.path.join(d, "media", "song.m4a"), 440, 6, codec=("-c:a", "aac"))
        whole = self.hear(self.made(d, "--fast"))
        server = self.serve(d)
        for at in (0, 12.5, 17.3):
            with self.subTest(at):
                r, x = self.part(server, p, at)
                self.assertAlmostEqual(r["length"], 20 - at, delta=0.05)
                self.same(x, whole, at)

    def test_joined_clips_and_a_trimmed_title(self):
        d, p = self.show(9, disc={"format": "bluray"}, audio={"codec": "lpcm", "dither": "none", "speech": [], "music": [{"file": "media/song.wav", "start": 3}]})
        self.sine(os.path.join(d, "media", "song.wav"), 440, 12)
        server, t = self.serve(d), p["titles"][0]
        t.update({"in": 2, "out": 8.5})
        self.write(d, p)
        whole = self.hear(self.made(d, "--fast"))
        self.same(self.part(server, p, 6)[1], whole, 4)
        self.assertLess(loud(self.part(server, p, 0)[1], 0.1, 1.9), -80)         # (before its start there is nothing)
        for k in ("in", "out", "source"):
            del t[k]
        t["clips"] = [{"source": "media/film.mp4", "in": 1, "out": 5}, {"source": "media/film.mp4", "in": 2, "out": 9}]
        self.write(d, p)
        whole = self.hear(self.made(d, "--fast"))
        self.same(self.part(server, p, 6.5)[1], whole, 6.5)

    def test_a_page_s_audio_can_ask_for_it(self):
        """<audio> sends no header: the token is in the address, as a picture's is; and it asks for a range."""
        d, p = self.show(3, audio={"gain_db": 3})
        server = self.serve(d)
        r, _ = self.part(server, p, 0)
        for token, want in ((server.app.token, 206), ("no", 401)):
            ask = urllib.request.Request(f"{server.base}/api/sound_preview?id={r['id']}&token={token}", headers={"Range": "bytes=0-"})
            try:
                with urllib.request.urlopen(ask, timeout=60) as a:
                    status = a.status
                    self.assertEqual(a.headers["Content-Range"], f"bytes 0-{r['bytes'] - 1}/{r['bytes']}")
            except urllib.error.HTTPError as e:
                status = e.code
            self.assertEqual(status, want)

    def test_loudness_comes_when_it_is_measured(self):
        d, p = self.show(12, audio={"loudness": -30})
        server = self.serve(d)
        soon, x = self.part(server, p, 0)
        self.assertEqual(soon["loudness"], "measuring")
        done, y = self.part(server, p, 0, wait=True)
        self.assertEqual(done["loudness"], "done")
        self.assertLess(loud(y, 2, 8), loud(x, 2, 8) - 2)
        self.assertEqual(self.part(server, p, 3)[0]["loudness"], "done")
        kept = self.kept("loudness-*")
        self.assertEqual(len(kept), 1)
        when = os.stat(kept[0]).st_mtime_ns
        self.made(d)                                   # (the build measures nothing again)
        self.assertEqual([(k, os.stat(k).st_mtime_ns) for k in self.kept("loudness-*")], [(kept[0], when)])

    def running(self):
        """The ffmpeg programs whose command names this test's folders."""
        r = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
        return [x for x in r.splitlines() if "ffmpeg" in x and "s16le" in x and any(f in x for f in self._own)]

    def test_ends(self):
        """A range of it is answered, a new one ends the one before, and no file is left."""
        d, p = self.show(4)
        self.sine(os.path.join(d, "media", "long.wav"), 440, 1900, rate=8000)
        p["titles"][0]["audio"].update(music=[{"file": "media/long.wav"}])
        self._own = [d]
        server = self.serve(d)
        first = fetch(server, "/api/sound_preview", {"project": p, "title": "t1", "from": 0})[2]
        status, head, got = fetch(server, f"/api/sound_preview?id={first['id']}", headers={"Range": "bytes=1000-1999"}, raw=True)
        self.assertEqual((status, len(got), head["Content-Range"]), (206, 1000, f"bytes 1000-1999/{first['bytes']}"))
        second = fetch(server, "/api/sound_preview", {"project": p, "title": "t1", "from": 1})[2]
        self.assertEqual(fetch(server, f"/api/sound_preview?id={first['id']}")[0], 404)
        self.assertEqual(fetch(server, "/api/sound_preview_end", {})[0], 200)
        self.assertEqual(fetch(server, f"/api/sound_preview?id={second['id']}")[0], 404)
        for _ in range(100):
            if not self.running():
                break
            time.sleep(0.1)
        self.assertEqual(self.running(), [])

    def test_levels_of_the_mix(self):
        d, p = self.show(6, None, audio={"loudness": -30, "music": [{"file": "media/song.wav", "volume_db": -6}]})
        self.sine(os.path.join(d, "media", "song.wav"), 440, 6)
        server = self.serve(d)
        ask = lambda: fetch(server, "/api/mix_levels", {"project": p, "title": "t1", "track": 0})[2]["loudness"]
        at = ask()
        p["titles"][0]["audio"]["music"][0]["volume_db"] = -12
        self.assertAlmostEqual(ask(), at - 6, delta=0.2)

    def test_speech(self):
        d, _ = self.show(3)
        status, _, r = fetch(self.serve(d), "/api/speech", {"path": "media/film.mp4"})
        self.assertEqual((status, r["places"]), (200, []))
        self.assertLess(r["floor_db"], 0)


class Voice(Sounds):
    def test_is_kept_as_flac(self):
        """What a recorder writes, MP4 in pieces and WebM without a length, becomes a FLAC of the right length."""
        d, _ = self.show(1)
        server = self.serve(d)
        for k, (kind, args) in enumerate((("audio/mp4", ("-c:a", "aac", "-movflags", "+frag_keyframe+empty_moov+default_base_moof", "-f", "mp4")),
                                          ("audio/webm;codecs=opus", ("-c:a", "libopus", "-live", "1", "-f", "webm")))):
            with self.subTest(kind):
                raw = self.ffmpeg("-f", "lavfi", "-i", "aevalsrc=exprs=0.25*min(1\\,min(t\\,3-t)/0.2)*sin(2*PI*500*t):s=48000:d=3", *args, "pipe:1")
                status, _, r = fetch(server, "/api/voice?type=" + urllib.parse.quote(kind), raw, {"Content-Type": "application/octet-stream"})
                self.assertEqual((status, r.get("path")), (200, f"media/voice-{k + 1}.flac"), r)
                self.assertAlmostEqual(r["duration"], 3, delta=0.06)
                self.assertAlmostEqual(r["peak_db"], -12, delta=0.6)
                self.assertAlmostEqual(tone(self.hear(os.path.join(d, r["path"])), 500, 1, 2), -18.06, delta=0.3)      # (one channel, heard at half)

    def test_rubbish_is_refused(self):
        d, _ = self.show(1)
        server = self.serve(d)
        before = os.listdir(os.path.join(d, "media"))
        self.assertGreaterEqual(fetch(server, "/api/voice?type=audio/mp4", b"no sound at all" * 100)[0], 400)
        self.assertGreaterEqual(fetch(server, "/api/voice?type=text/html", b"x")[0], 400)
        self.assertEqual(os.listdir(os.path.join(d, "media")), before)


class Travels(Sounds):
    """The files of music and voices go where their title goes."""
    AUDIO = {"own_db": -3, "speech": [[1, 2]], "music": [{"file": "media/song.wav", "volume_db": -12, "duck_db": 12}], "voice": [{"file": "media/words.wav", "start": 1, "duck_db": 9}]}

    def project(self, **more):
        d, p = self.show(6, audio=dict(self.AUDIO), title={"name": "Party", "fade": {"out": 2}})
        self.sine(os.path.join(d, "media", "song.wav"), 440, 3)
        self.sine(os.path.join(d, "media", "words.wav"), 660, 2)
        p.update(more)
        self.write(d, p)
        return d, p

    def same(self, a, b, *names):
        for name in names:
            with open(os.path.join(a, "media", name), "rb") as x, open(os.path.join(b, name if "/" in name else f"media/{name}"), "rb") as y:
                self.assertEqual(x.read(), y.read(), name)

    def test_copied_to_another_project(self):
        a, p = self.project()
        b, q = self.show(2)
        # (another file has the name of the song there: the song gets a name of its own)
        self.sine(os.path.join(b, "media", "song.wav"), 880, 1)
        s = self.serve(b)
        code, r = s.call("/api/paste", "POST", {"payload": {"type": "oncemore/clipboard", "version": 1, "kind": "title", "from": a, "items": p["titles"], "titles": []}, "project": q})
        self.assertEqual(code, 200, r)
        t = r["project"]["titles"][1]
        song = t["audio"]["music"][0]["file"]
        self.assertNotEqual(song, "media/song.wav")
        self.assertEqual(t["audio"], {**self.AUDIO, "music": [{**self.AUDIO["music"][0], "file": song}]})
        self.assertEqual(t["fade"], {"out": 2})
        self.same(a, b, "words.wav")
        with open(os.path.join(a, "media", "song.wav"), "rb") as x, open(os.path.join(b, song), "rb") as y:
            self.assertEqual(x.read(), y.read())
        self.write(b, r["project"])
        self.cli("validate", b)

    def test_in_a_project_template(self):
        """The song and the settings are the house's; what was said over that recording, and where it speaks, are its own."""
        a, p = self.project()
        s = self.serve(a)
        code, r = s.call("/api/save_project_template", "POST", {"name": "House", "project": p})
        self.assertEqual(code, 200, r)
        b = os.path.join(self.folder(), "new")
        self.assertEqual(s.call("/api/switch", "POST", {"path": b, "create": True})[0], 200)
        code, r = s.call("/api/new", "POST", {"template": r["id"]})
        self.assertEqual(code, 200, r)
        t = r["project"]["titles"][0]
        self.assertNotIn("source", t)
        self.assertEqual(t["fade"], {"out": 2})
        self.assertEqual({k: v for k, v in t["audio"].items() if k != "music"}, {"own_db": -3})
        song = t["audio"]["music"][0]
        self.assertEqual((song["volume_db"], song["duck_db"]), (-12, 12))
        with open(os.path.join(a, "media", "song.wav"), "rb") as x, open(os.path.join(b, song["file"]), "rb") as y:
            self.assertEqual(x.read(), y.read())

    def test_on_a_split_disc(self):
        d, p = self.project()
        p["titles"].append({"id": "t2", "source": "media/film.mp4", "audio": {"music": [{"file": "media/song.wav"}]}})
        p["menus"] = [{"id": "main", "buttons": [{"id": k, "label": k, "x": 60, "y": y, "action": f"title:{k}"} for k, y in (("t1", 100), ("t2", 200))]}]
        self.write(d, p)
        into = self.folder()
        r = self.cli("split-disc", d, "--into", into, "--even-if-fits", "--json")
        discs = json.loads(r.stdout.splitlines()[-1])["discs"]
        self.assertEqual([x["titles"] for x in discs], [["t1"], ["t2"]])
        for x, audio in zip(discs, (self.AUDIO, {"music": [{}]})):
            one = self.read(x["folder"])["titles"][0]["audio"]
            self.assertEqual(sorted(one), sorted(audio))
            for piece in one["music"] + one.get("voice", []):
                self.assertTrue(os.path.isfile(os.path.join(x["folder"], piece["file"])), piece)
            self.cli("validate", x["folder"])
        # and it is heard there
        x = self.hear(self.made(discs[1]["folder"], "--fast"))
        self.assertGreater(tone(x, 440, 0.5, 2.5), -20)


class Room(Sounds):
    def test_songs_that_repeat(self):
        """The free space asked for has the round of each: once, however many titles it is under, and not when it is there."""
        d, p = self.show(8, audio={"music": [{"file": "media/song.wav", "repeat": True}]})
        self.sine(os.path.join(d, "media", "song.wav"), 440, 3)
        p["titles"].append(dict(json.loads(json.dumps(p["titles"][0])), id="t2"))
        songs = [t["audio"]["music"][0] for t in p["titles"]]
        self.write(d, p)
        asks = lambda: test_2_encode.Room.asks(self, d, "dvd")
        needed, said = asks()
        self.assertIn("the songs that repeat", said)
        for x in songs:
            x["repeat"] = False
        self.write(d, p)
        plain, said = asks()
        self.assertNotIn("the songs that repeat", said)
        self.assertEqual(needed - plain, 3 * HZ * 2 * 3)
        songs[0]["repeat"] = True
        self.write(d, p)
        self.made(d, "--fast")
        self.assertEqual([os.path.getsize(f) // 1000 for f in self.kept("loop-*.wav")], [(needed - plain) // 1000])
        songs[0]["volume_db"] = -6
        self.write(d, p)
        self.assertNotIn("the songs that repeat", asks()[1])


class Many(Sounds):
    def test_ninety_nine_of_each(self):
        """99 songs and 99 voices, with as few open files as macOS starts an app with."""
        d, p = self.show(10, None)
        for k in range(99):
            self.sine(os.path.join(d, "media", f"s{k}.wav"), 440, 0.2, 0.1)
        p["titles"][0]["audio"] = {"speech": [], "music": [{"file": f"media/s{k}.wav", "start": k * 0.1, "fade_in": 0.02} for k in range(99)],
                                   "voice": [{"file": f"media/s{k}.wav", "start": k * 0.1, "to": 0.05} for k in range(99)]}
        self.write(d, p)
        out = os.path.join(self.folder(), "disc")
        r = subprocess.run(["sh", "-c", 'ulimit -S -n 256; exec "$@"', "sh", self.engine, "cli", "build", d, "-o", out],
                           env=dict(os.environ, **self.home()), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        x = self.hear(out)
        for at in (0.5, 5, 9.5):
            self.assertGreater(tone(x, 440, at, at + 0.3), -40)


if __name__ == "__main__":
    main()
