"""the eight menus of the film, made by oncemore's own designs out of the film's own pictures: menus.py <engine> <out folder>"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
B, OUT = sys.argv[1:3]; B = os.path.abspath(B); H = os.path.dirname(os.path.abspath(__file__)); C = H + "/clips/"
def t(i, n, f, ch=()): return dict(id=i, name=n, source=C + f + ".mp4", chapters=[0] if not ch else [{"time": x, "name": y} for x, y in ch])
CASES = [
 ("m0", "curtain", "Swan Lake", "Winter gala 2026", [t("t1", "The whole show", "ballet"), t("t2", "Act one", "ballet"), t("t3", "Act two", "ballet"), t("t4", "Curtain call", "ballet")]),
 ("m1", "headline", "Live", "One night at the arena", [t("t1", "Play the show", "concert"), t("t2", "Songs", "concert"), t("t3", "Encore", "concert")]),
 ("m2", "candle", "Winter fair", "December 2026", [t("t1", "The evening", "candles"), t("t2", "The cake", "candles"), t("t3", "Photos", "candles")]),
 ("m3", "programme", "Above the clouds", "A film in four parts", [t("t1", "The climb", "hills"), t("t2", "North", "hills"), t("t3", "South", "hills"), t("t4", "Making of", "hills")]),
 ("m4", "night", "Night drive", "Episode one", [t("t1", "The drive", "city"), t("t2", "Harbour", "city"), t("t3", "Sunrise", "city")]),
 ("m5", "horizon", "Our summer", "Seven days by the sea", [t("t1", "All seven days", "sea"), t("t2", "The boat", "sea"), t("t3", "Last evening", "sea")]),
 ("m6", "postcards", "Hello from the coast", "Summer 2026", [t("t1", "The sea", "sea"), t("t2", "The hills", "hills"), t("t3", "The harbour", "city"), t("t4", "The concert", "concert")]),
 ("m7", "tracklist", "Songs", "Live at the arena", [t("t1", "Opening", "concert"), t("t2", "Glass house", "concert"), t("t3", "Slow fire", "concert"), t("t4", "Runaway", "concert"), t("t5", "Northern sky", "concert"), t("t6", "Encore", "concert")]),
]
def one(c):
    n, design, head, sub, titles = c; d = f"{H}/proj/{n}"; os.makedirs(d, exist_ok=True)
    json.dump(dict(version=1, disc=dict(label=n.upper(), standard="NTSC", aspect="16:9", format="bluray"), titles=titles, menus=[]), open(d + "/project.oncemore.json", "w"))
    e = dict(os.environ, ONCEMORE_CONFIG=H + "/cfg")
    r = subprocess.run([B, "cli", "design", "make", d, "--design", design, "--heading", head, "--sub", sub], capture_output=True, text=True, env=e)
    if r.returncode: return n, r.stdout + r.stderr
    # in HD, as on the Blu-ray: built with titles of a second, and the pictures of the work folder put together (the words, then the chosen button)
    p = json.load(open(d + "/project.oncemore.json"))
    for x in p["titles"]: x["source"] = H + "/clips/second.mp4"; x["chapters"] = [0]; x.pop("auto_chapter_menu", None)
    keep = p["menus"][0]; p["menus"] = [keep]
    for b in keep["buttons"]:
        if b["action"].startswith(("menu:", "chapter:")): b["action"] = "title:t1"
    json.dump(p, open(d + "/project.oncemore.json", "w"))
    q = subprocess.run([B, "cli", "build", d, "-o", d + "/out", "--keep-work"], capture_output=True, text=True, env=e)
    if not q.returncode: q = subprocess.run([sys.executable, H + "/hd.py", d, f"{OUT}/{n}.png"], capture_output=True, text=True)
    return n, design, q.returncode, (q.stdout + q.stderr)[-300:]
os.makedirs(OUT, exist_ok=True)
with ThreadPoolExecutor(3) as ex:
    for r in ex.map(one, CASES): print(*r)
