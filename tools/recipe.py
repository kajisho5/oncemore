#!/usr/bin/env python3
"""Whether oncemore still encodes the same, so that an update keeps every encoded video (DECISIONS §531).

    python tools/recipe.py --engine <oncemore-core>            (after a change to one of MODULES)
    python tools/recipe.py --engine <oncemore-core> --record   (after RECIPE was raised)

What the cache keeps is named after RECIPE in rust/src/prodenv.rs, a number raised by hand when the same project gives
other bytes. tests/golden/recipe.json has the number, the text of the modules that make them as it was when somebody
last looked, and what the reference titles below were then, for each ffmpeg. The first form makes them again: the same
bytes, and the text is noted; other bytes, and it says so and notes nothing. tests/test_same_encodes_531.py fails while
the text is another than the one noted.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from golden import ffmpeg_key, sha256_file  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "rust", "src")
NOTED = os.path.join(ROOT, "tests", "golden", "recipe.json")
# what makes a picture or a sound (tests/test_2_uhd_cache.py finds one that is missing here)
MODULES = ("encode", "menu", "lpcmfix", "bdstart", "bluray", "bdmenu", "clips", "pulldown", "project", "pipe", "bdfit", "uhd", "bdkind", "look",
           "titleoverlay", "captions", "h264disc", "psd", "png4", "typeset", "fontfaces", "kept", "symbols", "linkfx", "navigation",
           "soundmix", "fades", "lights", "lines", "textfx")
TITLES = [
    {"id": "plain", "source": "media/a.mp4"},
    {"id": "film", "source": "media/b.mp4", "audio": {"codec": "lpcm"}, "fade": {"in": 0.5, "out": 0.5}},
    {"id": "clips", "clips": [{"source": "media/a.mp4", "in": 0.5, "out": 1.5, "transition": "fade", "transition_duration": 0.3},
                              {"source": "media/b.mp4", "adjust": {"brightness": 0.1}}]},
    {"id": "look", "source": "media/a.mp4", "adjust": {"brightness": 0.1, "saturation": 1.2}, "rotate": 180,
     "overlays": [{"file": "media/logo.png", "x": 20, "y": 20, "w": 120, "h": 80, "start": 0.5, "end": 1.5, "fade_in": 0.2}]},
    {"id": "sound", "source": "media/a.mp4", "audio": {"gain_db": -3, "denoise_db": 6, "music": [{"file": "media/song.wav", "start": 0}],
                                                       "voice": [{"file": "media/voice.wav", "start": 0.5}]}},
]


def recipe():
    with open(os.path.join(SRC, "prodenv.rs"), encoding="utf-8") as f:
        return re.search(r'pub const RECIPE: &str = "([^"]+)"', f.read())[1]


def text():
    h = hashlib.sha256()
    for m in MODULES:
        with open(os.path.join(SRC, m + ".rs"), encoding="utf-8") as f:
            h.update(f.read().encode())
    return h.hexdigest()[:16]


def noted():
    with open(NOTED, encoding="utf-8") as f:
        return json.load(f)


def reference(engine, work):
    """{"dvd": the SHA-256 of every video the cache keeps of the reference titles, "bluray": ...}"""
    media = os.path.join(work, "p", "media")
    os.makedirs(media)
    names = "-colorspace bt709 -color_primaries bt709 -color_trc bt709 -c:v libx264 -preset ultrafast -threads 1 -c:a aac -shortest".split()
    for out, args in {
            "a.mp4": ["-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30000/1001:d=2,format=yuv420p", "-f", "lavfi", "-i", "sine=440:duration=2", *names],
            "b.mp4": ["-f", "lavfi", "-i", "testsrc2=s=1280x720:r=24000/1001:d=2,format=yuv420p", "-f", "lavfi", "-i", "sine=300:duration=2", *names],
            "logo.png": ["-f", "lavfi", "-i", "color=red@0.6:s=120x80:d=1,format=rgba", "-frames:v", "1"],
            "song.wav": ["-f", "lavfi", "-i", "sine=600:duration=2"], "voice.wav": ["-f", "lavfi", "-i", "sine=200:duration=1"]}.items():
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *args, os.path.join(media, out)], check=True)
    found = {}
    for fmt in ("dvd", "bluray"):
        with open(os.path.join(work, "p", "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "RECIPE", "format": fmt, "standard": "NTSC", "aspect": "16:9", "first_play": "title:plain"},
                       "menus": [], "titles": TITLES}, f)
        env = {**os.environ, "ONCEMORE_THREADS": "1", "ONCEMORE_CACHE": os.path.join(work, "cache-" + fmt), "ONCEMORE_CONFIG": os.path.join(work, "config")}
        p = subprocess.run([os.path.abspath(engine), "cli", "build", os.path.join(work, "p"), "-o", os.path.join(work, fmt), "--fast"],
                           env=env, capture_output=True, text=True)
        if p.returncode:
            raise SystemExit(f"{fmt}: the reference titles were not built:\n{(p.stdout + p.stderr)[-2000:]}")
        found[fmt] = sorted(sha256_file(n) for n in glob.glob(os.path.join(glob.escape(work), "cache-" + fmt, "**", "*.mpg"), recursive=True))
        assert len(found[fmt]) >= len(TITLES), (fmt, found[fmt])
    return found


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--engine", required=True)
    a.add_argument("--record", action="store_true", help="RECIPE was raised: note what the titles are now")
    args = a.parse_args()
    key, have = ffmpeg_key(), noted() if os.path.exists(NOTED) else {"titles": {}}
    with tempfile.TemporaryDirectory(prefix="recipe-") as work:
        found = reference(args.engine, work)
    if args.record:
        if have.get("recipe") == recipe():
            raise SystemExit(f"RECIPE is still {recipe()}: raise it in rust/src/prodenv.rs first")
        have = {"titles": {key: found}}
    elif recipe() != have.get("recipe"):
        raise SystemExit("RECIPE was raised: note the new titles with --record")
    elif key not in have["titles"]:
        raise SystemExit(f"nothing is noted for {key}: run this where one of these is: {', '.join(have['titles'])}")
    else:
        other = [f"{fmt} ({len(set(kept) - set(have['titles'][key][fmt]))} of {len(kept)} videos)" for fmt, kept in found.items()
                 if kept != have["titles"][key][fmt]]
        if other:
            raise SystemExit(f"encoded in another way: {', '.join(other)}. If that is meant, raise RECIPE in rust/src/prodenv.rs, empty SAME_ENCODES "
                             "there, and run this with --record")
    with open(NOTED, "w", encoding="utf-8") as f:
        json.dump({"recipe": recipe(), "text": text(), "titles": have["titles"]}, f, indent=1, sort_keys=True)
        f.write("\n")
    print(f"RECIPE {recipe()}: {'noted' if args.record else 'the same'} ({sum(map(len, found.values()))} videos, {key})")


if __name__ == "__main__":
    main()
