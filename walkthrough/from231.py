"""2.3.1 で「文字のまわりだけにする」を押したメニューを 2.4.0 で開き、PLAY の枠を MAKING と MENU にそろえる（一時的なブランチだけ）。

    python from231.py <oncemore-core> <project> <out>
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
CORE, PROJECT, OUT = (os.path.abspath(x) for x in sys.argv[1:4])
os.environ["ONCEMORE_RUST_BIN"] = CORE
from playwright.sync_api import sync_playwright  # noqa: E402
from tests import test_gui  # noqa: E402

os.makedirs(OUT, exist_ok=True)
f = os.path.join(PROJECT, "project.oncemore.json")
p = json.load(open(f, encoding="utf-8"))
m = p["menus"][0]
m["highlight_color"], m["select_color"], m["normal_color"] = "#FFD400", "#FF5A00", "#FFFFFF"
m["texts"][2].update(text="架空バンド 冬のライブ", size=22)
# サムネイルの枠：後ろに敷いた白い長方形（X・Y は 2 小さく、幅・高さは 4 大きく）。PLAY の枠は手で小さくしてある
m["shapes"] = [{"x": 350, "y": 98, "w": 300, "h": 204, "color": "#FFFFFF"}]
m["buttons"][0]["highlight_area"] = {"x": 356, "y": 340, "w": 70, "h": 28, "filled": False}
START = json.loads(json.dumps(m["buttons"][0]))
for i, b in enumerate(m["buttons"]):
    if i:
        b.pop("highlight_area", None)
        b["highlight"] = "frame"                 # 「周りに枠」
assert m["buttons"][0]["highlight_area"]["filled"] is False and "highlight" not in m["buttons"][0]      # 2.3.1 が書いた形
json.dump(p, open(f, "w", encoding="utf-8"), ensure_ascii=False)
log = []


def say(*x):
    print(*x, flush=True)
    log.append(" ".join(map(str, x)))


SIZES = """() => { const s = document.querySelector('#stage').getBoundingClientRect(), k = 480 / s.height, out = [];
  const add = (n, t, b, l, r) => out.push([n, 'top', ((t - s.top) * k).toFixed(2), 'height', ((b - t) * k).toFixed(2)].join(' '));
  for (const e of document.querySelectorAll('.stage .el.button.framed')) { const r = e.getBoundingClientRect(), a = getComputedStyle(e, '::after'); add(e.textContent.trim(), r.top + parseFloat(a.top), r.bottom - parseFloat(a.bottom)); }
  for (const e of document.querySelectorAll('.stage .hl-area')) { const r = e.getBoundingClientRect(); add('drawn', r.top, r.bottom); }
  return out; }"""
with sync_playwright() as pw:
    browser = pw.webkit.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="ja-JP", device_scale_factor=2)
    page.on("pageerror", lambda e: say("ERROR", e))
    page.on("dialog", lambda d: d.accept())
    server = test_gui.GuiServer(PROJECT, CORE)
    page.goto(f"{server.base}/#token={server.app.token}")
    page.wait_for_function("() => typeof S === 'object' && S.engine === 'rust' && S.project?.menus?.length === 1")
    page.evaluate("() => { LANG = 'ja'; renderAll(); }")

    def shot(name):
        page.mouse.move(5, 5)
        page.wait_for_function("() => S.routing?.[routingKey(curMenu())]?.buttons")
        page.wait_for_timeout(700)
        page.screenshot(path=os.path.join(OUT, name + ".png"))
        say(name, page.evaluate(SIZES), "overlaps:", page.locator(".stage .overlap").count())

    # 1. 左の一覧でメニューを開く
    page.get_by_text("menu1", exact=True).first.click()
    page.locator(".stage .thumb-pv img").first.wait_for()
    shot("a-opened")
    # 2. PLAY をクリックする
    page.locator(".stage .el.button", has_text="PLAY").click()
    page.locator("#both-in-one .hint").wait_for()
    say("says:", page.locator("#both-in-one .hint").inner_text(), page.locator("#both-in-one button").all_inner_texts())
    shot("b-play-chosen")
    # 3. いちばん上の「文字のまわりだけにする」を押す
    page.get_by_role("button", name="文字のまわりだけにする", exact=True).click()
    page.wait_for_function("() => S.project.menus[0].buttons[0].highlight === 'text_frame'")
    shot("c-pressed")
    for i, w in enumerate(("PLAY", "MAKING", "MENU")):
        page.locator(".stage .el.button", has_text=w).click()
        page.wait_for_function(f"() => S.element?.i === {i}")
        say(w, "highlight:", page.locator("#inspector select[data-k='highlight'] option:checked").inner_text())
    # メニューの空いた所をクリックして選択を外し、ディスクと同じ画で見る
    page.evaluate("() => { S.element = null; S.sels = []; renderMain(); renderInspector(); }")
    shot("d-not-chosen")
    page.get_by_role("button", name="ディスクと同じ画で表示").click()
    page.locator(".stage img.exact").wait_for(timeout=60000)
    shot("e-as-on-the-disc")
    page.get_by_role("button", name="ディスクと同じ画で表示").click()
    say("shapes:", page.evaluate("JSON.stringify(S.project.menus[0].shapes)"))
    # 4. 使った人と同じ順：ハイライトを枠に変える（赤い線）→「文字のまわりだけにする」
    page.evaluate("(b) => commit((p) => { p.menus[0].buttons[0] = b; })", START)
    page.wait_for_function("() => S.project.menus[0].buttons[0].highlight_area")
    page.locator(".stage .el.button", has_text="PLAY").click()
    sel = page.locator("#inspector select[data-k='highlight']")
    say("kinds:", sel.locator("option").all_inner_texts())
    sel.select_option(label="画像と文字に枠")
    page.locator("#both-fix").wait_for()
    shot("f-frame-around-both")
    say("says:", page.locator("#both-in-one .hint").inner_text(), page.locator("#both-in-one button").all_inner_texts())
    page.get_by_role("button", name="文字のまわりだけにする", exact=True).click()
    page.wait_for_function("() => S.project.menus[0].buttons[0].highlight === 'text_frame'")
    shot("g-pressed-after-that")
    say("PLAY:", page.evaluate("JSON.stringify(S.project.menus[0].buttons[0])"))
    page.wait_for_function("() => S.saveState === 'saved' && !S.saveTimer")
    server.close()
    browser.close()
open(os.path.join(OUT, "from231.log"), "w", encoding="utf-8").write("\n".join(log))
