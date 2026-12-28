"""枠と文字の色を状態ごとに決める欄と、色を文字で貼る欄を、アプリの画面で確かめる（一時的なブランチだけ）。

    python look_lit.py <oncemore-core> <project> <out>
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
    open(os.path.join(OUT, "lit.log"), "w", encoding="utf-8").write("\n".join(log))


p = json.load(open(f, encoding="utf-8"))
m = p["menus"][0]
for b, k in zip(m["buttons"], ("text_frame", "frame", "frame")):
    b.pop("highlight_area", None)
    b["highlight"] = k
m.update({"normal_color": "#FFFFFF", "highlight_color": "#FFD400", "shapes": []})
font = m["buttons"][0].get("font")
t = p["titles"][0]["id"]
mixed = {"id": "chapters", "background": m.get("background"), "background_color": "#0B1A2E", "texts": [], "buttons": []}
for i in range(8):
    x, y = 70 + 150 * (i % 4), 70 + 150 * (i // 4)
    mixed["buttons"].append({"id": f"c{i}", "label": str(i + 1), "x": x, "y": y + 92, "size": 18, "action": f"title:{t}", "highlight": "frame",
                             "thumbnail": {"x": x, "y": y, "w": 124, "h": 82}, **({"font": font} if font else {})})
for l, x in (("BACK", 70), ("PREV", 430), ("NEXT", 560)):
    mixed["buttons"].append({"id": l.lower(), "label": l, "x": x, "y": 400, "size": 20, "action": f"menu:{m['id']}", "highlight": "shape", **({"font": font} if font else {})})
p["menus"] = [m, mixed]
json.dump(p, open(f, "w", encoding="utf-8"), ensure_ascii=False)

with sync_playwright() as pw:
    browser = pw.webkit.launch()
    ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="ja-JP", device_scale_factor=2)
    page = ctx.new_page()
    page.on("pageerror", lambda e: say("ERROR", e))
    page.on("dialog", lambda d: d.accept())
    server = test_gui.GuiServer(PROJECT, CORE)
    page.goto(f"{server.base}/#token={server.app.token}")
    page.wait_for_function("() => typeof S === 'object' && S.engine === 'rust' && S.project")

    def shot(name, to="#inspector .cs-set"):
        page.mouse.move(5, 5)
        if to:
            page.evaluate("(q) => { const x = document.querySelector(q), i = document.querySelector('#inspector'); if (x) i.scrollTop += x.getBoundingClientRect().top - i.getBoundingClientRect().top - 40; }", to)
        page.wait_for_timeout(900)
        page.screenshot(path=os.path.join(OUT, name + ".png"))
        say("picture", name)

    def saved(*keys):
        return page.evaluate("(ks) => JSON.stringify(Object.fromEntries(ks.map((k) => [k, curMenu()[k]])))", list(keys))

    def text_of(label):
        return page.locator("#inspector").get_by_label(label + "（番号）", exact=True)

    def put(label, words):
        x = text_of(label)
        x.scroll_into_view_if_needed()
        x.fill(words)
        x.press("Enter")
        page.wait_for_timeout(600)

    LOOK = ("normal_color", "highlight_color", "highlight_text_color", "highlight_width", "normal_width", "select_color")
    try:
        # 1. サムネの枠と、文字の色が混ざったページ
        page.evaluate("() => { LANG = 'ja'; select('menu', 'chapters'); renderAll(); }")
        page.locator(".stage .thumb-pv img").first.wait_for()
        shot("1-mixed")
        # 2. 3つとも白い枠のメニュー。選択中の文字の色に印を付ける
        page.evaluate("(id) => { select('menu', id); renderAll(); }", m["id"])
        page.locator(".stage .thumb-pv img").first.wait_for()
        shot("2-frames-before")
        page.locator("#inspector").get_by_role("checkbox", name="選択中の文字の色").check()
        page.wait_for_timeout(700)
        say("ticked:", saved(*LOOK))
        shot("3-text-ticked")
        page.locator("#inspector").get_by_role("button", name="枠の色は変えない").click()
        page.wait_for_timeout(700)
        say("kept:", saved(*LOOK))
        shot("4-frame-kept")
        # 3. 色を文字で貼る
        for words in ("0, 17, 100, 0", "C0 M100 Y100 K0", "255, 212, 0", "＃３３Ａ１ＦＦ", "#FFD400"):
            put("選択中の文字の色", words)
            say("pasted", words, "->", saved("highlight_text_color"), "| shown:", text_of("選択中の文字の色").input_value())
        put("選択中の文字の色", "きいろ")
        say("not a colour ->", saved("highlight_text_color"), "|", page.locator("#inspector .clr-bad").first.inner_text())
        shot("5-not-a-colour", None)
        page.evaluate("() => { renderInspector(); }")
        # 4. 太さを状態ごとに
        for label, v in (("選択中の枠の太さ（px）", "6"), ("非選択時の枠の太さ（px）", "1")):
            x = page.locator("#inspector .field", has_text=label).locator("input[type=number]")
            x.fill(v)
            x.press("Tab")
            page.wait_for_timeout(500)
        put("選択中の枠の色", "#33A1FF")
        say("widths:", saved(*LOOK))
        shot("6-both-on-a-dvd")
        # 5. ディスクと同じ画
        page.locator("#exact").click()
        page.wait_for_function("() => S.preview && !S.previewBusy", timeout=120000)
        shot("7-as-on-the-disc")
        # 6. ボタンのプロパティ、テーマ、長方形
        page.locator(".stage .el.button", has_text="MAKING").first.click()
        page.wait_for_timeout(500)
        shot("8-button", None)
        shot("8-button-colours")
        page.evaluate("() => { select('disc'); renderAll(); }")
        page.wait_for_timeout(800)
        page.evaluate("() => document.querySelector('[data-theme-colour]')?.scrollIntoView({ block: 'center' })")
        shot("9-theme", None)
        say("colour fields without a number:", page.evaluate("() => document.querySelectorAll('input[type=color]:not([data-text]):not([data-theme-pick])').length"))
    except Exception as e:  # noqa: BLE001
        say("STOPPED", repr(e)[:900])
        shot("z-stopped", None)
    server.close() if hasattr(server, "close") else None
    browser.close()
