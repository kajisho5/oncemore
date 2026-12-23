"""The film's numbers, out of what rust/tools/speed.py measured of oncemore 2.0.0 (its JSON files), so that none is typed by hand.

    python data/numbers.py <lines of Rust> <x.json> ...

A part whose time is mostly the reading of its test data ("Layer break") is left out of the list, and stays in the total.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
rows, commands, app, streams = {}, {}, {}, {}
for path in sys.argv[2:]:
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    rows.update({r["part"]: r for r in (d.get("parts") or {}).get("rows", [])})
    commands.update({r["command"]: r for r in d.get("commands") or []})
    app.update(d.get("app") or {})
    streams.update({r["stream"]: r for r in d.get("streams") or []})


def took(s):
    return f"{s:.1f} s" if s >= 10 else f"{s:.2f} s" if s >= 1 else f"{s * 1000:.0f} ms" if s >= 0.01 else f"{s * 1000:.1f} ms"


def hero(kind, title, sub, r):
    n = r["python"] / r["rust"]
    return f"{kind}|{title}|{sub}|{took(r['python'])}|{took(r['rust'])}|{n:.0f}" if n >= 20 else \
        f"{kind}|{title}|{sub}|{took(r['python'])}|{took(r['rust'])}|{n:.1f}"


drawn = rows["Menu rendering"]
words = "Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen".split()
many = words[int(drawn["python"] / drawn["rust"]) - 2]
start = {"python": app["python"]["start"], "rust": app["rust"]["start"]}
heroes = [
    hero("engine", "DVD authoring", "From your project to the disc.", rows["DVD authoring"]),
    hero("rail", "Launch", "From start to the first answer.", start),
    hero("discs", "Menu rendering", f"{many} in the time of one.", drawn),
    hero("domino", "Disc simulator", "Every button, every jump, before you burn.", rows["Disc simulator"]),
    hero("wave", "Studio sound", "20 minutes of 24-bit, 96 kHz.", streams["24-bit 96 kHz stereo"]),
    hero("ring", "Blu-ray planning", "What goes where on the disc.", rows["Blu-ray planning"]),
    hero("panels", "Pop-up menus", "Compiled for Blu-ray.", rows["Pop-up menus"]),
    hero("flags", "Chapters from silence", "Every pause in the show, found.", rows["Chapters from silence"]),
    hero("stairs", "Subtitles", "Text to picture, line by line.", rows["Subtitle pictures"]),
    hero("checks", "Project check", "All the rules of the disc.", {k: app[k]["check after an edit"] for k in ("python", "rust")}),
]
listed = sorted((r for r in rows.values() if r["part"] != "Layer break"), key=lambda r: -r["ratio"])
total = sum(r["python"] for r in rows.values()) / sum(r["rust"] for r in rows.values())
cases = sum(r["cases"] for r in rows.values())
for name, text in (("heroes.txt", "\n".join(heroes)), ("parts.txt", "\n".join(f"{r['ratio']:.1f} {r['part']}" for r in listed)),
                   ("all.txt", f"{total:.1f}"), ("lines.txt", f"{int(sys.argv[1]):,}"), ("cases.txt", "\n".join(f"{r['cases']} {r['part']}" for r in rows.values())),
                   ("memory.txt", f"{app['python']['memory']:.1f} {app['rust']['memory']:.1f}")):
    with open(os.path.join(HERE, name), "w", encoding="utf-8") as f:
        f.write(text + "\n")
print("\n".join(heroes), f"\ntotal {total:.1f}, {cases:,} cases, {len(listed)} listed, memory", app["python"]["memory"], app["rust"]["memory"])
