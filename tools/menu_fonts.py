"""The fonts the menu designs are set in, taken from their projects and made ready for the app (DECISIONS §494).

    python tools/menu_fonts.py --check          the files in oncemore/fonts are those SOURCES.txt names
    python tools/menu_fonts.py --make [FOLDER]   make them again (network, and fontTools: pip install fonttools)

A developer's tool: the result is in the repository, and nothing of the app or its build runs this.

Every source is a file of one commit of github.com/google/fonts, with its SHA-256 here. A font that comes with all
its weights in one file is cut to the one weight the designs use, because ffmpeg's drawtext draws only the weight such a
file begins with. A cut font is a changed one: it carries a name of its own ("Oncemore ..."), as the licence (SIL OFL
1.1) asks where the first name is reserved.
"""

import argparse
import hashlib
import os
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "oncemore", "fonts")
COMMIT = "ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9"
BASE = f"https://raw.githubusercontent.com/google/fonts/{COMMIT}/ofl/"

# the file made; its source under ofl/ and what that is; for a cut one its axes and its own family name
FONTS = [
    ("ZenOldMincho-SemiBold", "zenoldmincho/ZenOldMincho-SemiBold.ttf", None, None),
    ("ZenKakuGothicNew-Medium", "zenkakugothicnew/ZenKakuGothicNew-Medium.ttf", None, None),
    ("ZenKakuGothicNew-Bold", "zenkakugothicnew/ZenKakuGothicNew-Bold.ttf", None, None),
    ("ZenMaruGothic-Medium", "zenmarugothic/ZenMaruGothic-Medium.ttf", None, None),
    ("DelaGothicOne-Regular", "delagothicone/DelaGothicOne-Regular.ttf", None, None),
    ("GreatVibes-Regular", "greatvibes/GreatVibes-Regular.ttf", None, None),
    ("BebasNeue-Regular", "bebasneue/BebasNeue-Regular.ttf", None, None),
    ("Italiana-Regular", "italiana/Italiana-Regular.ttf", None, None),
    ("OncemoreCormorant-SemiBold", "cormorant/Cormorant[wght].ttf", {"wght": 600}, "Oncemore Cormorant"),
    ("OncemoreSerifDisplay-Medium", "playfairdisplay/PlayfairDisplay[wght].ttf", {"wght": 560}, "Oncemore Serif Display"),
    ("OncemoreFraunces-SemiBold", "fraunces/Fraunces[SOFT,WONK,opsz,wght].ttf", {"wght": 640, "opsz": 72, "SOFT": 0, "WONK": 0}, "Oncemore Fraunces"),
    ("OncemoreArchivo-ExpandedBlack", "archivo/Archivo[wdth,wght].ttf", {"wght": 900, "wdth": 125}, "Oncemore Archivo Expanded"),
    ("OncemoreArchivo-Medium", "archivo/Archivo[wdth,wght].ttf", {"wght": 560, "wdth": 112}, "Oncemore Archivo"),
    ("OncemoreSyne-ExtraBold", "syne/Syne[wght].ttf", {"wght": 800}, "Oncemore Syne"),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def listed():
    """SOURCES.txt as {file: its SHA-256}, and {source: its SHA-256}."""
    made, sources = {}, {}
    with open(os.path.join(OUT, "SOURCES.txt"), encoding="utf-8") as f:
        for line in f:
            w = line.split()
            if len(w) == 3 and w[0] in ("file", "source"):
                (made if w[0] == "file" else sources)[w[1]] = w[2]
    return made, sources


def check():
    made, _ = listed()
    bad = [f"{n}: not listed in SOURCES.txt" for n in sorted(os.listdir(OUT)) if n != "SOURCES.txt" and n not in made]
    for name, want in made.items():
        path = os.path.join(OUT, name)
        if not os.path.isfile(path):
            bad.append(f"{name}: missing")
            continue
        with open(path, "rb") as f:
            if sha(f.read()) != want:
                bad.append(f"{name}: not the file SOURCES.txt names")
    return bad


def rename(font, family, style):
    """Its own family name in place of the project's; the licence and the copyright stay."""
    full, ps = f"{family} {style}", f"{family.replace(' ', '')}-{style.replace(' ', '')}"
    names = font["name"]
    for i in (3, 4, 6, 16, 17, 21, 22, 25):
        names.removeNames(nameID=i)
    for i, v in ((1, family), (2, "Regular"), (3, f"{ps};oncemore"), (4, full), (6, ps), (16, family), (17, style)):
        names.removeNames(nameID=i)
        names.setName(v, i, 3, 1, 0x409)
    if "STAT" in font:
        del font["STAT"]


def make(folder):
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont

    def get(path):
        local = os.path.join(folder, path.replace("/", "_"))
        if not os.path.isfile(local):
            with urllib.request.urlopen(BASE + urllib.request.quote(path)) as r, open(local, "wb") as f:
                f.write(r.read())
        with open(local, "rb") as f:
            return local, f.read()
    known = listed()[1] if os.path.isfile(os.path.join(OUT, "SOURCES.txt")) else {}
    os.makedirs(OUT, exist_ok=True)
    sources, made = {}, {}

    def source(path):
        local, data = get(path)
        sources[path] = sha(data)
        if known.get(path, sources[path]) != sources[path]:
            sys.exit(f"{path}: not the file it was (SHA-256 {sources[path]}, SOURCES.txt says {known[path]})")
        return local, data

    def put(name, data):
        with open(os.path.join(OUT, name), "wb") as f:
            f.write(data)
        made[name] = sha(data)
    for name, path, axes, family in FONTS:
        local, data = source(path)
        if axes:
            font = instantiateVariableFont(TTFont(local, recalcTimestamp=False), axes)
            rename(font, family, name.split("-")[1].replace("ExpandedBlack", "Black"))
            font["OS/2"].usWeightClass = 400       # (the only weight of its family: a page asks for no other)
            font.save(os.path.join(OUT, name + ".ttf"))
            with open(os.path.join(OUT, name + ".ttf"), "rb") as f:
                data = f.read()
        put(name + ".ttf", data)
        project = path.split("/")[0]
        put(f"OFL-{project}.txt", source(f"{project}/OFL.txt")[1])
    with open(os.path.join(OUT, "SOURCES.txt"), "w", encoding="utf-8") as f:
        f.write("The fonts of the menu designs. Made by tools/menu_fonts.py; do not edit.\n\n"
                f"All are under the SIL Open Font License 1.1 (OFL-*.txt), from github.com/google/fonts at commit\n{COMMIT}, folder ofl/.\n"
                "A name that begins with Oncemore is a font cut to one weight of its source and named anew:\n\n")
        for name, path, axes, family in FONTS:
            if axes:
                f.write(f"{name}.ttf: {path} at {', '.join(f'{k} {v}' for k, v in axes.items())}\n")
        f.write("\nSHA-256\n\n")
        for k, v in sources.items():
            f.write(f"source {k} {v}\n")
        for k, v in made.items():
            f.write(f"file {k} {v}\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--make", nargs="?", const="", metavar="FOLDER", help="where the sources are kept (default: a temporary folder)")
    a = ap.parse_args()
    if a.make is not None:
        if a.make:
            make(a.make)
        else:
            with tempfile.TemporaryDirectory() as d:
                make(d)
    bad = check()
    print("\n".join(bad) or f"oncemore/fonts: {len(listed()[0])} files as listed")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
