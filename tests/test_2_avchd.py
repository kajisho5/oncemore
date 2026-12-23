"""AVCHD (2.0): 1080 at 50 / 59.94 full pictures a second, for the disc or for one title, on a card or in an image for a
Blu-ray disc (DECISIONS, 2.0 avchd)."""

import os
import struct
import subprocess
import sys

from oncemore import tools
from tests.engine20 import Case, main

H264 = ("-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast")


def video_codes(clpi):
    """(video_format, frame_rate) and the stream's bytes a second, as a clip's information file says them"""
    with open(clpi, "rb") as f:
        data = f.read()
    # (ProgramInfo: length, reserved, how many; of the first its packet, the PMT's PID and how many streams)
    at = struct.unpack(">I", data[12:16])[0] + 14
    while data[at + 3] != 0x1B:
        at += 3 + data[at + 2]
    return (data[at + 4] >> 4, data[at + 4] & 15), struct.unpack(">I", data[52:56])[0]


def least_gap(m2ts):
    """The least time between two packets of the stream, in ticks of 27 MHz"""
    with open(m2ts, "rb") as f:
        data = f.read()
    times = [struct.unpack(">I", data[i:i + 4])[0] & 0x3FFFFFFF for i in range(0, len(data) - 191, 192)]
    return min(b - a for a, b in zip(times, times[1:]) if b > a)


class Avchd(Case):
    def project(self, d, titles, standard="NTSC", menus=(), **disc):
        return {"version": 1, "disc": {"label": "CARD", "standard": standard, "aspect": "16:9", "format": "bluray",
                                       "first_play": "menu:m" if menus else f"title:{titles[0]['id']}",
                                       "bluray": {"end_black": 0}, **disc},
                "titles": titles, "menus": list(menus)}

    def made(self, d, name="out", *more, command="build"):
        """The project built as AVCHD: {title: (its stream, its codes and rate)} and the last event"""
        out = os.path.join(d, name)
        # (and the card or disc is tried: played by the app's own player, all of it read)
        done = self.events(command, d, "--format", "avchd", "--fast", "-o", out, "--try", *more)[-1]
        self.assertNotIn("error", done, done)
        self.assertEqual((done["tried"].get("faults"), done["tried"].get("first")), (0, None), done["tried"])
        return done

    @staticmethod
    def clips(bdmv, stream="STREAM", clip=".CPI", ts=".MTS"):
        folder = os.path.join(bdmv, stream)
        out = []
        for name in sorted(os.listdir(folder)):
            base = os.path.splitext(name)[0]
            out.append((os.path.join(folder, name), *video_codes(os.path.join(bdmv, "CLIPINF", base + clip))))
        return out

    def test_python_refuses(self):
        d = self.folder()
        t = {"id": "a", "source": "a.mp4"}
        self.python_refuses(self.project(d, [t], avchd={"video": "progressive"}), "disc.avchd")
        self.python_refuses(self.project(d, [{**t, "avchd_video": "usual"}]), "titles[0].avchd_video")
        r = subprocess.run([sys.executable, "-m", "oncemore", "iso", d, "--format", "avchd", "-o", "x.iso"],
                           capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.assertIn("needs oncemore 2.0", r.stdout + r.stderr)

    def test_smoother(self):
        """A 59.94p title becomes 1080p at level 4.2, no packet closer than 28 Mbit/s; a 29.97p one, film and the
        menu stay as they are."""
        d = self.folder()
        self.video(os.path.join(d, "fast.mp4"), 1.5, rate="60000/1001", video=H264)
        self.video(os.path.join(d, "slow.mp4"), 1.5, rate="30000/1001", video=H264)
        self.video(os.path.join(d, "film.mp4"), 1.5, rate="24000/1001", video=H264)
        menu = {"id": "m", "buttons": [{"id": "b", "label": "Go", "x": 100, "y": 300, "action": "title:fast"}]}
        self.write(d, self.project(d, [{"id": "fast", "source": "fast.mp4"}, {"id": "slow", "source": "slow.mp4"},
                                       {"id": "film", "source": "film.mp4"}], menus=[menu], avchd={"video": "progressive"}))
        done = self.made(d)
        text = "\n".join(done["warnings"])
        self.assertIn("1 title(s) at 59.94 pictures a second: only a player made for AVCHD 2.0", text)
        self.assertNotIn("shows each twice", text)
        clips = self.clips(done["avchd"])
        self.assertEqual(sorted(c[1:] for c in clips),
                         [((4, 4), 6000000), ((4, 4), 6000000), ((6, 1), 6000000), ((6, 7), 3500000)])
        fast = next(c[0] for c in clips if c[1] == (6, 7))
        v = self.probe(fast)["streams"][0]
        self.assertEqual((v["width"], v["height"], v["profile"], v["level"], v["r_frame_rate"], v["field_order"]),
                         (1920, 1080, "Constrained Baseline" if v["profile"] == "Constrained Baseline" else "High", 42,
                          "60000/1001", "progressive"))
        self.assertGreaterEqual(least_gap(fast), int(188 * 8 / 28e6 * 27e6) - 1)
        keys = [float(x) for x in self.frames(fast, "-skip_frame", "nokey")]
        self.assertLess(max(b - a for a, b in zip(keys, keys[1:])) if len(keys) > 1 else 0, 1.01)

    @staticmethod
    def frames(path, *more):
        out = subprocess.run([tools.find("ffprobe"), "-v", "error", *more, "-select_streams", "v:0", "-show_entries", "frame=pts_time",
                              "-of", "csv=p=0", path], capture_output=True, text=True, check=True).stdout
        return [x.strip(",") for x in out.split() if x.strip(",")]

    def test_fields_become_pictures(self):
        """1080i at 25: 50 pictures a second, two next to each other different (each field its own picture)."""
        d = self.folder()
        self.ffmpeg("-f", "lavfi", "-i", "testsrc=size=1920x1080:rate=50:duration=1", "-vf", "tinterlace=interleave_top,setfield=tff",
                    "-c:v", "libx264", "-preset", "ultrafast", "-flags", "+ildct+ilme", "-x264-params", "tff=1", "-pix_fmt", "yuv420p",
                    os.path.join(d, "i.mp4"))
        self.write(d, self.project(d, [{"id": "i", "source": "i.mp4"}], "PAL", avchd={"video": "progressive"}))
        clips = self.clips(self.made(d)["avchd"])
        self.assertEqual([c[1:] for c in clips], [((6, 6), 3500000)])
        n = len(self.frames(clips[0][0]))
        self.assertGreaterEqual(n, 48)
        # (a hash of each picture: a doubled one has its neighbour's)
        sums = self.ffmpeg("-i", clips[0][0], "-map", "0:v", "-vf", "scale=64:36,format=gray", "-f", "framemd5", "-").decode()
        sums = [x.split(",")[-1].strip() for x in sums.splitlines() if not x.startswith("#")]
        same = sum(a == b for a, b in zip(sums, sums[1:]))
        self.assertLess(same, len(sums) // 3, sums)

    def test_one_title(self):
        """A title's own answer stands over the disc's, either way; one that has no more pictures is told so."""
        d = self.folder()
        self.video(os.path.join(d, "fast.mp4"), 1, rate="60000/1001", video=H264)
        self.video(os.path.join(d, "slow.mp4"), 1, rate="30000/1001", video=H264)
        self.write(d, self.project(d, [{"id": "a", "source": "fast.mp4", "avchd_video": "usual"},
                                       {"id": "b", "source": "slow.mp4", "avchd_video": "progressive"}],
                                   avchd={"video": "progressive"}))
        done = self.made(d)
        self.assertEqual([c[1:] for c in self.clips(done["avchd"])], [((4, 4), 6000000), ((6, 7), 3500000)])
        said = [c for c in done["warning_codes"].values() if c["code"] == "avchd_repeats"] if "warning_codes" in done else None
        if said is not None:
            self.assertEqual(said[0]["params"]["title"], "b")
        self.assertIn("title 'b' has 29.97 pictures a second", "\n".join(done["warnings"]))
        # (the disc usual, one title asked)
        p = self.read(d)
        del p["disc"]["avchd"]
        self.write(d, p)
        self.assertEqual([c[1] for c in self.clips(self.made(d, "again")["avchd"])], [(4, 4), (6, 7)])

    def test_usual_unchanged(self):
        """disc.avchd "usual" is a project without it: the same files but the streams, and the same names in the cache."""
        d = self.folder()
        self.video(os.path.join(d, "fast.mp4"), 1, rate="60000/1001", video=H264)
        p = self.project(d, [{"id": "a", "source": "fast.mp4"}])
        self.write(d, p)
        one = self.made(d, "one")
        p["disc"]["avchd"] = {"video": "usual"}
        self.write(d, p)
        r = self.cli("build", d, "--format", "avchd", "--fast", "-o", os.path.join(d, "two"))
        self.assertIn("unchanged (cached)", r.stdout + r.stderr)
        for sub, _, names in os.walk(one["avchd"]):
            for name in names:
                a = os.path.join(sub, name)
                with open(a, "rb") as f, open(a.replace("/one/", "/two/"), "rb") as g:
                    self.assertEqual(f.read(), g.read(), name)

    def test_image(self):
        """`iso --format avchd`: BDMV at the top of the image, with a Blu-ray's own long names."""
        d = self.folder()
        self.video(os.path.join(d, "fast.mp4"), 1, rate="60000/1001", video=H264)
        self.write(d, self.project(d, [{"id": "a", "source": "fast.mp4"}], avchd={"video": "progressive"},
                                   bluray={"end_black": 1}))
        iso = os.path.join(d, "card.iso")
        done = self.events("iso", d, "--format", "avchd", "--fast", "--keep-work", "-o", iso)[-1]
        self.assertNotIn("error", done, done)
        self.assertEqual((done["disc"]["format"], done["disc"]["target"]), ("avchd", "BD25"))
        clips = self.clips(done["bdmv"], clip=".clpi", ts=".m2ts")
        # (the title and the black after it: the same kind of picture)
        self.assertEqual([c[1:] for c in clips], [((6, 7), 3500000)] * 2)
        with open(iso, "rb") as f:
            data = f.read()
        self.assertTrue("index.bdmv".encode("latin-1") in data or "index.bdmv".encode("utf-16-be") in data)
        self.assertIn(b"00000.m2ts" if b"00000.m2ts" in data else b"00001.m2ts", data)

    def test_copied(self):
        """A 1080p59.94 recording goes on as it is; one too fast with its sound is refused with both numbers."""
        d = self.folder()
        x264 = "keyint=60:min-keyint=1:slices=4:aud=1:nal-hrd=vbr:bluray-compat=1"
        self.video(os.path.join(d, "ok.mp4"), 1.5, "1920x1080", "60000/1001",
                   video=("-c:v", "libx264", "-preset", "fast", "-profile:v", "high", "-level", "4.2", "-b:v", "8M", "-maxrate", "10M",
                          "-bufsize", "10M", "-pix_fmt", "yuv420p", "-x264-params", x264))
        t = {"id": "a", "source": "ok.mp4", "transcode": False}
        self.write(d, self.project(d, [t], avchd={"video": "progressive"}))
        done = self.made(d)
        self.assertNotIn("is encoded for the Blu-ray anyway", "\n".join(done["warnings"]))
        clip = self.clips(done["avchd"])[0]
        self.assertEqual(clip[1:], ((6, 7), 3500000))
        md5 = lambda f: self.ffmpeg("-i", f, "-map", "0:v:0", "-f", "md5", "-").strip()  # noqa: E731
        self.assertEqual(md5(clip[0]), md5(os.path.join(d, "ok.mp4")))
        # left to itself ("auto", what a new title has) it goes on as it is too, and says so
        t["transcode"] = "auto"
        self.write(d, self.project(d, [t], avchd={"video": "progressive"}))
        done = self.made(d, "auto")
        self.assertTrue(done["auto"]["a"]["copy"], done["auto"])
        self.assertEqual(md5(self.clips(done["avchd"])[0][0]), md5(os.path.join(d, "ok.mp4")))
        t["transcode"] = False
        self.write(d, self.project(d, [t], avchd={"video": "progressive"}))
        # (noise at 27 Mbit/s)
        self.video(os.path.join(d, "ok.mp4"), 1.5, "1920x1080", "60000/1001",
                   video=("-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high", "-level", "4.2", "-b:v", "32M", "-maxrate",
                          "32M", "-bufsize", "10M", "-pix_fmt", "yuv420p", "-x264-params", x264 + ":filler=1", "-vf", "noise=alls=60:allf=t"))
        r = self.cli("build", d, "--format", "avchd", "--fast", "-o", os.path.join(d, "no"), "--json", ok=False)
        self.assertIn("Mbit/s with its sound; AVCHD allows 28", r.stdout)
        self.assertIn('"avchd_copy_fast"', r.stdout)
        # (and that one is encoded when it is left to itself, not refused)
        t["transcode"] = "auto"
        self.write(d, self.project(d, [t], avchd={"video": "progressive"}))
        done = self.made(d, "auto2")
        self.assertEqual((done["auto"]["a"]["copy"], done["auto"]["a"]["why"]), (False, "video"))
        self.assertRegex(done["auto"]["a"]["said"][0], r"^the video bitrate is [\d.]+ Mbit/s \(at most 26\.\d\)$")


if __name__ == "__main__":
    main()
