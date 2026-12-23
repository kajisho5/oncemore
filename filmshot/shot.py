"""the window of oncemore for the film: shot.py <engine> <out>   (English, 1440x900 at two pixels a point)"""
import json, os, shutil, sys, tempfile
BIN, OUT = [os.path.abspath(x) for x in sys.argv[1:3]]; H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(H))
P = tempfile.mkdtemp() + "/Winter gala"; os.makedirs(P + "/media"); os.makedirs(OUT, exist_ok=True)
for f in os.listdir(H + "/media"): shutil.copy(f"{H}/media/{f}", f"{P}/media/{f}")
from PIL import Image
for n in ("ballet", "concert"): Image.open(f"{H}/pics/{n}.jpg").save(f"{P}/media/{n}.png")
import subprocess
subprocess.run(["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-ss", "40", "-i", H + "/film.m4a", "-t", "360", "-ac", "2", "-c:a", "aac", "-b:a", "160k", P + "/media/Commentary.m4a"], check=True)
def ts(s): return f"{int(s)//3600:02d}:{int(s)//60%60:02d}:{int(s)%60:02d},{int(s*1000)%1000:03d}"
LINES = ["Good evening, and welcome.", "The snow falls on the town square.", "Clara opens the first present.", "And the clock strikes twelve.", "The waltz of the flowers.", "A journey by night.", "The whole company, one last time.", "Thank you, and good night."]
with open(P + "/media/English.srt", "w") as f:
    for i in range(24): f.write(f"{i+1}\n{ts(4 + i*14.8)} --> {ts(4 + i*14.8 + 13.4)}\n{LINES[i % len(LINES)]}\n\n")
ch = lambda *a: [{"time": s, "name": n} for s, n in a]
json.dump({"version": 1,
  "disc": {"label": "WINTER_GALA", "standard": "NTSC", "aspect": "16:9", "format": "bluray", "first_play": "menu:main"},
  "titles": [
    {"id": "t1", "name": "Opening night", "source": "media/Opening night.mp4", "chapters": ch((0, "Overture"), (40, "Clara"), (100, "The snow"), (160, "Waltz"), (220, "By the sea"), (280, "Finale"), (330, "Curtain call")),
     "audio_tracks": [{"source": "media/Opening night.mp4", "lang": "en"}, {"source": "media/Commentary.m4a", "lang": "en"}], "subtitles": [{"file": "media/English.srt", "lang": "en"}], "end_action": "menu:main"},
    {"id": "t2", "name": "Act one", "source": "media/Act one.mp4", "chapters": ch((0, "Start"), (60, "Second scene")), "end_action": "menu:main"},
    {"id": "t3", "name": "Act two", "source": "media/Act two.mp4", "chapters": ch((0, "Start"), (80, "Second scene")), "end_action": "menu:main"},
    {"id": "t4", "name": "Behind the scenes", "source": "media/Behind the scenes.mp4", "chapters": [0], "end_action": "menu:main"},
    {"id": "t5", "name": "The summer tour", "source": "media/The summer tour.mp4", "chapters": [0], "end_action": "menu:main"}],
  "menus": [
    {"id": "main", "background": "media/ballet.png", "texts": [{"text": "Winter Gala", "x": 60, "y": 60, "size": 54, "color": "#FFFFFF"}],
     "buttons": [{"id": "b1", "label": "Play all", "x": 60, "y": 330, "action": "title:t1"}, {"id": "b2", "label": "Act one", "x": 210, "y": 330, "action": "title:t2"}, {"id": "b3", "label": "Act two", "x": 350, "y": 330, "action": "title:t3"}, {"id": "b4", "label": "Scenes", "x": 490, "y": 330, "action": "menu:scenes"}, {"id": "b5", "label": "Behind the scenes", "x": 60, "y": 380, "action": "title:t4"}, {"id": "b6", "label": "The summer tour", "x": 350, "y": 380, "action": "title:t5"}]},
    {"id": "scenes", "background": "media/concert.png", "texts": [{"text": "Scenes", "x": 60, "y": 40, "size": 40, "color": "#FFFFFF"}],
     "buttons": [{"id": "c1", "label": "Overture", "x": 60, "y": 230, "action": "chapter:t1:1", "size": 20}, {"id": "c2", "label": "The snow", "x": 280, "y": 230, "action": "chapter:t1:3", "size": 20}, {"id": "c3", "label": "Finale", "x": 500, "y": 230, "action": "chapter:t1:6", "size": 20}, {"id": "back", "label": "Back", "x": 60, "y": 400, "action": "menu:main", "size": 20}]}]},
  open(P + "/project.oncemore.json", "w"), indent=1)
from tests import test_gui
from playwright.sync_api import sync_playwright
def loaded(g, sel, n): g.wait_for_function("([s, n]) => { const a = [...document.querySelectorAll(s)]; return a.length >= n && a.every((i) => i.complete && i.naturalWidth); }", arg=[sel, n], timeout=180000)
server = test_gui.GuiServer(P, BIN)
with sync_playwright() as p:
    g = p.chromium.launch().new_page(viewport={"width": 1440, "height": 900}, locale="en-US", device_scale_factor=2); errors = []; g.on("pageerror", lambda e: errors.append(str(e))); g.on("dialog", lambda d: d.accept())
    g.goto(f"{server.base}/#token={server.app.token}"); g.wait_for_selector(".nav-item"); g.wait_for_timeout(1500)
    # (the path of a trial folder says nothing: it is left out of the picture)
    g.add_style_tag(content="#statusbar > .mono:last-child { visibility: hidden }")
    g.locator(".nav-item", has_text="Opening night").first.dblclick(); g.wait_for_selector(".tl-wave"); loaded(g, ".tl-wave", 2)
    r = g.locator(".tl-ruler, #tl-ruler").first.bounding_box(); print("ruler", r)
    g.screenshot(path=OUT + "/title0.png")
    g.evaluate("() => { const v = document.querySelector('video'); if (v) v.currentTime = 164.5; }"); g.wait_for_timeout(6000); loaded(g, ".tl-wave", 2); loaded(g, ".tl-lane.video img", 3); g.wait_for_timeout(1500)
    g.screenshot(path=OUT + "/title.png")
    g.locator(".nav-item", has_text="main").first.dblclick(); g.wait_for_timeout(5000); loaded(g, ".tl-wave", 2); g.screenshot(path=OUT + "/menu.png")
    print("errors", errors[:3], g.evaluate("() => document.fonts ? [...document.fonts].filter(f => f.status == 'loaded').map(f => f.family) : 0"))
server.close()
