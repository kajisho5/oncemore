"""サムネイルと長方形の枠線を、アプリの画面で確かめる（一時的なブランチだけ）。

    python look_lines.py <oncemore-core> <project> <out>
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
log = []


def say(*x):
    print(*x, flush=True)
    log.append(" ".join(map(str, x)))
    open(os.path.join(OUT, "lines.log"), "w", encoding="utf-8").write("\n".join(log))


p = json.load(open(f, encoding="utf-8"))
m = p["menus"][0]
play = next(b for b in m["buttons"] if b.get("thumbnail"))
play["thumbnail"].pop("border", None)
play.pop("highlight_area", None)
play["highlight"] = "text_frame"
th = play["thumbnail"]
# 白い長方形を後ろに敷いて、枠の代わりにしている状態から始める
m["shapes"] = [{"x": th["x"] - 2, "y": th["y"] - 2, "w": th["w"] + 4, "h": th["h"] + 4, "color": "#FFFFFF"}]
m2 = json.loads(json.dumps(m))
m2["id"] = "menu2"
p["menus"] = [m, m2]
json.dump(p, open(f, "w", encoding="utf-8"), ensure_ascii=False)
I = m["buttons"].index(play)

with sync_playwright() as pw:
    browser = pw.webkit.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="ja-JP", device_scale_factor=2)
    page.on("pageerror", lambda e: say("ERROR", e))
    page.on("dialog", lambda d: d.accept())
    server = test_gui.GuiServer(PROJECT, CORE)
    page.goto(f"{server.base}/#token={server.app.token}")
    page.wait_for_function("() => typeof S === 'object' && S.engine === 'rust' && S.project")
    page.evaluate("(id) => { LANG = 'ja'; select('menu', id); renderAll(); }", m["id"])
    page.locator(f".stage .thumb-pv[data-thumb='{I}'] img").wait_for()

    def shot(name):
        page.mouse.move(5, 5)
        page.wait_for_timeout(900)
        page.screenshot(path=os.path.join(OUT, name + ".png"))
        say("picture", name)

    def props():
        return page.evaluate("""() => [...document.querySelectorAll('#inspector h2, #inspector h3, #inspector .field')].map((n) => n.innerText.replace(/\\n/g, ' ').trim().slice(0, 40)).slice(0, 26)""")

    shot("0-before")
    # 白い長方形を消す：ふちをクリックして Delete
    box = page.locator(".stage .el.shape").bounding_box()
    page.mouse.click(box["x"] + 1, box["y"] + box["height"] / 2)
    page.wait_for_timeout(400)
    say("pressed on the edge:", page.evaluate("JSON.stringify(S.element)"))
    shot("1-rectangle")
    page.evaluate("() => { S.element = { kind: 'shape', i: 0 }; S.sels = [S.element]; renderAll(); }")
    page.locator("#inspector").get_by_role("button", name="削除", exact=True).click()
    page.wait_for_function("() => !(curMenu().shapes || []).length")
    # サムネイルをクリックして、枠線に印を付ける
    page.locator(f".stage .thumb-pv[data-thumb='{I}']").click()
    page.wait_for_timeout(500)
    say("properties:", json.dumps(props(), ensure_ascii=False))
    shot("2-picture-pressed")
    page.locator("#inspector").get_by_label("枠線", exact=True).check()
    page.locator(".stage .thumb-line").wait_for()
    shot("3-border-on")
    for name, v in (("太さ", "3"),):
        fld = page.locator("#inspector").get_by_label(name, exact=True)
        fld.fill(v)
        fld.press("Tab")
    page.locator("#th-line-x").fill(str(th["w"] + 12))
    page.locator("#th-line-x").press("Tab")
    page.locator("#th-line-y").fill(str(th["h"] + 12))
    page.locator("#th-line-y").press("Tab")
    page.wait_for_timeout(600)
    shot("4-larger-and-thicker")
    say("thumbnail:", json.dumps(page.evaluate(f"curMenu().buttons[{I}].thumbnail"), ensure_ascii=False))
    for q in ("rounded", "ellipse"):
        page.evaluate("([i, q]) => commit((p) => { p.menus[0].buttons[i].thumbnail.mask = q; })", [I, q])
        page.wait_for_timeout(900)
        shot("5-" + q)
    page.evaluate("(i) => commit((p) => { delete p.menus[0].buttons[i].thumbnail.mask; })", I)
    say("overlaps:", page.locator(".stage .overlap").count())
    # 長方形を足して、塗りを外す
    page.evaluate("() => commit((p) => { (p.menus[0].shapes = p.menus[0].shapes || []).push({ x: 90, y: 300, w: 180, h: 60, color: '#FFFFFF' }); })")
    page.locator(".stage .el.shape").click()
    page.locator("#inspector").get_by_label("塗り", exact=True).uncheck()
    page.wait_for_timeout(500)
    shot("6-rectangle-line")
    # 絵とディスクの見え方：プレビュー
    page.wait_for_function("() => S.saveState === 'saved' && !S.saveTimer")
    page.locator("#tool-preview").click()
    page.locator("#sim-screen").wait_for(timeout=60000)
    page.wait_for_timeout(2500)
    shot("7-preview")
    page.get_by_title("プレビューを閉じる").click()
    # プロパティの位置：ボタンの文字間隔を見たまま、次のページのボタンへ
    page.evaluate("(id) => select('menu', id)", m["id"])
    other = 1 if I == 0 else 0
    page.locator(f".stage .el.button[data-i='{other}']").click()
    page.wait_for_timeout(300)
    page.locator("#st-tracking").scroll_into_view_if_needed()
    page.locator("#st-tracking").focus()
    shot("8-place-kept-a")
    page.evaluate("() => select('menu', 'menu2')")
    page.wait_for_timeout(500)
    page.locator(f".stage .el.button[data-i='{other}']").click()
    page.wait_for_timeout(500)
    shot("9-place-kept-b")
    # 英語でも、はみ出しがないか
    page.evaluate("(id) => { LANG = 'en'; select('menu', id); renderAll(); }", m["id"])
    page.locator(f".stage .thumb-pv[data-thumb='{I}']").click()
    page.wait_for_timeout(500)
    shot("a-english")
    wide = page.evaluate("""() => { const e = document.querySelector('#inspector'); return [...e.querySelectorAll('*')].filter((n) => n.getClientRects().length && n.getBoundingClientRect().right > e.getBoundingClientRect().right + 1).map((n) => n.id || n.className || n.tagName).slice(0, 8); }""")
    say("too wide:", json.dumps(wide))
    server.close()
    browser.close()
