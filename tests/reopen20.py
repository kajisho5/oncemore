"""The discs the tests of discs opened again start from (2.0): one project built as a DVD and as a Blu-ray, once for all of
a test run, and a disc writer that only copies what it is told to burn."""

import atexit
import json
import os
import shutil
import stat
import tempfile

from oncemore.scaffold import sample_project

from .engine20 import Case

BUILT = {}


PART = [{"id": "part", "name": "Part", "items": ["t1:2"], "end_action": "stop"},
        {"id": "ends", "name": "Ends", "items": ["t1:1", "t1:3"], "end_action": "stop"}]


def project(**disc):
    """Two titles with chapters, two sound tracks and a subtitle, and a menu whose buttons do one thing each."""
    d = sample_project()
    d["disc"].update({"label": "HOLIDAY", "first_play": "menu:main", **disc})
    d["titles"] = [
        {"id": "t1", "name": "One", "source": "a.mp4", "chapters": [0, 2, 4], "end_action": "menu:main",
         "audio_tracks": [{"source": "a.mp4", "lang": "ja", "default": True}, {"source": "low.wav", "lang": "en"}],
         "subtitles": [{"file": "a.srt", "lang": "ja"}]},
        {"id": "t2", "name": "Two", "source": "b.mp4", "chapters": [0, 2], "end_action": "menu:main"}]
    m = d["menus"][0]
    m.pop("background", None)
    m.pop("audio", None)
    m.update({"background_color": "#203040"})
    m["buttons"] = [{"id": "one", "label": "ONE", "x": 120, "y": 160, "action": "title:t1"},
                    {"id": "two", "label": "TWO", "x": 120, "y": 220, "action": "title:t2"},
                    {"id": "ch", "label": "CHAPTER", "x": 120, "y": 280, "action": "chapter:t1:2"},
                    {"id": "all", "label": "ALL", "x": 120, "y": 340, "action": "playall"}]
    d["menus"] = [m]
    return d


class Discs(Case):
    @classmethod
    def source(cls):
        """The folder of the project the discs are built from."""
        if "src" not in BUILT:
            top = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-2-reopen-"))
            atexit.register(shutil.rmtree, top, True)
            src = os.path.join(top, "src")
            os.makedirs(src)
            for name, n, hz, look in (("a", 6, 440, "testsrc2"), ("b", 4, 880, "smptehdbars")):
                cls.ffmpeg("-f", "lavfi", "-i", f"{look}=s=640x360:r=30000/1001:d={n}", "-f", "lavfi", "-i", f"sine={hz}:d={n}",
                           "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                           os.path.join(src, f"{name}.mp4"))
            cls.ffmpeg("-f", "lavfi", "-i", "sine=220:d=6:r=48000", os.path.join(src, "low.wav"))
            with open(os.path.join(src, "a.srt"), "w", encoding="utf-8") as f:
                f.write("1\n00:00:01,000 --> 00:00:02,500\nHello there\n\n2\n00:00:03,000 --> 00:00:04,500\nGood bye\n")
            BUILT.update(top=top, src=src)
        return BUILT["src"]

    def built(self, kind, playlists=(), **disc):
        """The folder of the disc, built once: "dvd" or "bluray" (or one of its own with other settings of the disc)."""
        key = kind + json.dumps([playlists, disc], sort_keys=True)
        if key not in BUILT:
            src = self.source()
            d = project(format=kind, **({"bluray": {"video": "720"}} if kind == "bluray" else {}), **disc)
            self.write(src, dict(d, playlists=list(playlists)) if playlists else d)
            out = os.path.join(BUILT["top"], f"disc{len(BUILT)}", "HOLIDAY")
            self.cli("build", src, "-o", out, "--fast", "--no-cache")
            BUILT[key] = out
        return BUILT[key]

    def copy(self, folder, name="Copied disc"):
        """A copy of a disc's folder that a test may hurt."""
        to = os.path.join(self.folder(), name)
        shutil.copytree(folder, to)
        return to

    def writer(self):
        """(the environment with a disc writer that copies the image, where the copies go)"""
        d = self.folder()
        out = os.path.join(d, "burned")
        os.makedirs(out)
        path = os.path.join(d, "growisofs")
        with open(path, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\nfor a in \"$@\"; do case \"$a\" in *=*.iso) cp \"${a#*=}\" "
                    f"'{out}'/$(basename \"${{a%%=*}}\").iso;; esac; done\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        # (a Mac's: `hdiutil burn IMAGE … -device DEVICE`; everything else it is asked is the real one's)
        path = os.path.join(d, "hdiutil")
        with open(path, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\n[ \"$1\" = burn ] || exec /usr/bin/hdiutil \"$@\"\n[ \"$2\" = -list ] && exit 0\n"
                    "image=$2; to=; while [ $# -gt 0 ]; do [ \"$1\" = -device ] && to=$2; shift; done\n"
                    f"cp \"$image\" '{out}'/$(basename \"$to\").iso\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        return {"PATH": d + os.pathsep + os.environ.get("PATH", "")}, out

    @staticmethod
    def tree(folder):
        """{path: bytes} of a disc's folder, hidden files left out."""
        out = {}
        for top, dirs, names in os.walk(folder):
            dirs[:] = [x for x in dirs if not x.startswith(".")]
            for n in names:
                if not n.startswith("."):
                    p = os.path.join(top, n)
                    with open(p, "rb") as f:
                        out[os.path.relpath(p, folder)] = f.read()
        return out

    def finish(self, server, job):
        """The job's events once it is over."""
        import time
        events, at = [], 0
        while True:
            _, r = server.call(f"/api/jobs/{job}?since={at}")
            events += r["events"]
            at = r["next"]
            if r["done"]:
                return events
            time.sleep(0.05)
