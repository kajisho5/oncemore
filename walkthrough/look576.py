"""直したアプリの画面を、本物のブラウザで開いて絵に残す（一時的なブランチだけで使う）。素材と名前は架空。

    python look576.py <oncemore-core> <out> <browser>
"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
CORE, OUT, BROWSER = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3]
os.environ["ONCEMORE_RUST_BIN"] = CORE

from playwright.sync_api import sync_playwright  # noqa: E402
from tests import test_gui  # noqa: E402

FONT = "media/fonts/OncemoreArchivo-Medium.ttf"
os.makedirs(OUT, exist_ok=True)
folder = os.path.join(OUT, "project-" + BROWSER)
os.makedirs(os.path.join(folder, "media", "fonts"))
for f in ("background.png", "stage.mp4", "making.mp4"):
    shutil.copy(os.path.join(HERE, "material", f), os.path.join(folder, "media", f))
shutil.copy(os.path.join(ROOT, "oncemore", "fonts", "OncemoreArchivo-Medium.ttf"), os.path.join(folder, FONT))
word = {"y": 342, "size": 22, "color": "#FFFFFF", "font": FONT, "letter_spacing": 2, "highlight": "frame"}
PROJECT = {"version": 1, "disc": {"label": "SAMPLE_STAGE", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:menu1", "target": "DVD5"},
           "titles": [{"id": "t1", "name": "PLAY", "source": "media/stage.mp4", "chapters": [0, 8, 16], "end_action": "menu:menu1",
                       "auto_chapter_menu": {"id": "chapters", "back": "menu:menu1"}},
                      {"id": "t2", "name": "MAKING", "source": "media/making.mp4", "chapters": [0], "end_action": "menu:menu1"}],
           "menus": [{"id": "menu1", "background": "media/background.png", "background_color": "#0B1A2E", "highlight_color": "#9FD8FF",
                      "select_color": "#FFFFFF", "highlight_width": 2, "texts": [],
                      "shapes": [{"x": 352, "y": 100, "w": 292, "h": 196, "color": "#DCEBFF"}],
                      "buttons": [{"id": "b1", "label": "PLAY", "x": 362, "action": "title:t1", "thumbnail": {"x": 354, "y": 102, "w": 288, "h": 192}, **word},
                                  {"id": "b2", "label": "MAKING", "x": 448, "action": "title:t2", **word},
                                  {"id": "b3", "label": "MENU", "x": 569, "action": "menu:chapters", **word}]}]}
FILE = os.path.join(folder, "project.oncemore.json")


def write(p):
    with open(FILE, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=1)


write(PROJECT)
told = {}
server = test_gui.GuiServer(folder, CORE)
with sync_playwright() as pw:
    browser = getattr(pw, BROWSER).launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="ja-JP", device_scale_factor=2)
    page.on("dialog", lambda d: d.accept())
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def shot(name):
        page.wait_for_timeout(1200)
        page.screenshot(path=os.path.join(OUT, f"{BROWSER}-{name}.png"))
        told[name] = {"bar": page.locator("#statusbar").inner_text().replace("\n", " ")[:160], "red": page.locator("#stage .overlap").count(),
                      "top": page.evaluate("() => document.querySelector('#both-in-one')?.innerText ?? null"),
                      "area": page.evaluate("() => S.project.menus[0].buttons[0].highlight_area ?? null")}

    def simulator(name):
        page.locator("#tool-preview").click()
        page.wait_for_timeout(9000)
        page.screenshot(path=os.path.join(OUT, f"{BROWSER}-{name}.png"))
        told[name] = page.evaluate("() => [...document.querySelectorAll('.sim-msg')].map((e) => e.innerText)")

    page.goto(f"{server.base}/#token={server.app.token}")
    page.wait_for_function("() => typeof S === 'object' && S.project?.menus?.length === 1")
    page.evaluate("() => { LANG = 'ja'; select('menu', 'menu1'); renderAll(); }")
    page.locator(".stage .thumb-pv[data-thumb='0'] img").wait_for()
    page.wait_for_timeout(2500)
    page.locator(".stage .thumb-pv[data-thumb='0']").click()
    page.wait_for_timeout(2500)
    shot("1-overlap")
    if page.locator("#both-in-one button").count():
        page.get_by_role("button", name="文字のまわりだけにする").click()
        page.wait_for_timeout(2500)
        shot("2-apart")
        page.locator("#inspector select[data-k='highlight']").scroll_into_view_if_needed()
        shot("3-apart-properties")
        page.evaluate("() => undo()")
        page.wait_for_timeout(2500)
        shot("4-undone")
    simulator("5-simulator-overlap")
    p = json.loads(json.dumps(PROJECT))
    p["menus"][0]["buttons"][0]["highlight_area"] = {"x": 354, "y": 336, "w": 73, "h": 28, "filled": False}
    del p["menus"][0]["buttons"][0]["highlight"]
    p["menus"][0]["buttons"][1]["bold"] = True
    write(p)
    page.goto("about:blank")
    page.goto(f"{server.base}/#token={server.app.token}")
    page.wait_for_function("() => typeof S === 'object' && S.project?.menus?.length === 1")
    page.evaluate("() => { LANG = 'ja'; select('menu', 'menu1'); renderAll(); }")
    page.wait_for_timeout(4000)
    shot("6-bold")
    told["6-issues"] = page.evaluate("() => problemsNow().map((i) => [i.path, errText(i)])")
    simulator("7-simulator-bold")
    told["errors"] = errors
    browser.close()
server.close()
with open(os.path.join(OUT, f"{BROWSER}.json"), "w", encoding="utf-8") as f:
    json.dump(told, f, ensure_ascii=False, indent=1)
print(json.dumps(told, ensure_ascii=False, indent=1))
