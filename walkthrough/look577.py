"""2.4.0 の画面を、見えている名前で触って撮る（一時的なブランチだけ）。

    python look577.py <oncemore-core> <project> <out>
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
m["highlight_color"], m["select_color"] = "#5BC2FF", "#FFD400"
m["texts"][2]["text"] = "架空バンド 冬のライブ"
m["texts"][2]["size"] = 22
m["normal_color"] = "#FFFFFF"                  # 普段も枠が出ている
for i, b in enumerate(m["buttons"]):
    b.pop("highlight_area", None)
    if i:
        b["highlight"] = "frame"
json.dump(p, open(f, "w", encoding="utf-8"), ensure_ascii=False)
PIC, WORDS = ".stage .thumb-pv[data-thumb='0']", ".stage .el.button[data-i='0']"
log = []


def say(*x):
    print(*x, flush=True)
    log.append(" ".join(map(str, x)))


with sync_playwright() as pw:
    kind = pw.webkit if os.environ.get("ONCEMORE_TEST_BROWSER") == "webkit" else pw.chromium
    browser = kind.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="ja-JP", device_scale_factor=2)
    page.on("pageerror", lambda e: say("ERROR", e))
    page.on("dialog", lambda d: d.accept())
    server = test_gui.GuiServer(PROJECT, CORE)
    page.goto(f"{server.base}/#token={server.app.token}")
    page.wait_for_function("() => typeof S === 'object' && S.engine === 'rust' && S.project?.menus?.length === 1")
    page.evaluate("() => { LANG = 'ja'; select('menu', 'menu1'); renderAll(); }")
    page.locator(f"{PIC} img").wait_for()
    at = lambda i=0: page.evaluate(f"(() => {{ const b = S.project.menus.at(-1).buttons[{i}]; return [b.x, b.y, b.thumbnail?.x, b.thumbnail?.y, b.highlight ?? null, b.highlight_area ?? null]; }})()")
    k = page.evaluate("() => { const r = document.querySelector('#stage').getBoundingClientRect(); return [r.width / 720, r.height / 480]; }")

    def routed():
        page.wait_for_function("() => S.routing?.[routingKey(curMenu())]?.buttons")
        page.wait_for_timeout(500)

    def shot(name):
        page.mouse.move(5, 5)
        page.wait_for_timeout(300)
        page.screenshot(path=os.path.join(OUT, name + ".png"))
        say(name, at(), "overlaps:", page.locator(".stage .overlap").count())

    def hold(sel, dx, dy, name):
        r = page.locator(sel).bounding_box()
        x, y = r["x"] + r["width"] / 2, r["y"] + r["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + dx * k[0], y + dy * k[1], steps=8)
        page.screenshot(path=os.path.join(OUT, name + "-held.png"))
        page.mouse.up()
        routed()

    page.locator(PIC).click()
    page.locator("#both-in-one .hint").wait_for()
    routed()
    shot("01-overlap")
    page.get_by_role("button", name="文字のまわりだけにする").click()
    routed()
    shot("02-around-the-text")
    frames = """() => { const s = document.querySelector('#stage').getBoundingClientRect(), k = 480 / s.height; return [...document.querySelectorAll('.stage .el.button.framed')].map((e) => { const r = e.getBoundingClientRect(), a = getComputedStyle(e, '::after');
      return [e.dataset.i, ((r.top + parseFloat(a.top) - s.top) * k).toFixed(2), ((r.bottom - parseFloat(a.bottom) - s.top) * k).toFixed(2), a.borderTopWidth, a.borderTopColor].join(' '); }); }"""
    say("frames (button, top, bottom, line, colour):", page.evaluate(frames))
    page.locator("#inspector select[data-k='highlight']").scroll_into_view_if_needed()
    shot("02b-the-list")
    page.locator(PIC).click()
    page.get_by_role("button", name="文字だけ（枠なし）にする").click()
    routed()
    shot("03-no-frame")
    page.locator("#inspector select[data-k='highlight']").scroll_into_view_if_needed()
    shot("04-the-list")
    say("list", page.locator("#inspector select[data-k='highlight'] option").all_inner_texts())
    hold(WORDS, 0, 40, "05-words")
    shot("05-words")
    page.evaluate("() => undo()")
    hold(PIC, -20, -30, "06-picture")
    shot("06-picture")
    page.evaluate("() => undo()")
    routed()
    page.click("#exact")
    page.locator(".stage img.exact").wait_for(timeout=60000)
    shot("07-as-on-the-disc")
    page.click("#exact")
    page.wait_for_function("() => S.saveState === 'saved' && !S.saveTimer")
    json.dump(json.load(open(f, encoding="utf-8")), open(os.path.join(OUT, "after.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    page.evaluate("() => addBlankMenu('menu2')")
    page.wait_for_function("() => S.project.menus.length === 2 && S.sel.id === 'menu2'")
    page.evaluate("() => { addMenuButton(); addMenuButton(); }")
    routed()
    page.evaluate("() => { S.element = null; S.sels = []; renderMain(); renderInspector(); }")
    shot("08-a-new-menu")
    say("frames (button, top, bottom, line, colour):", page.evaluate(frames))
    page.click("#exact")
    page.locator(".stage img.exact").wait_for(timeout=60000)
    shot("08b-as-on-the-disc")
    page.click("#exact")
    page.locator(".stage .el.button[data-i='1']").click()
    page.locator("#inspector select[data-k='highlight']").scroll_into_view_if_needed()
    shot("09-a-new-button")
    say("list", page.locator("#inspector select[data-k='highlight'] option").all_inner_texts(), page.locator("#inspector select[data-k='highlight'] option:checked").inner_text())
    page.locator("#btn-colours").scroll_into_view_if_needed()
    shot("10-the-colours")
    server.close()
    browser.close()
open(os.path.join(OUT, "look.log"), "w", encoding="utf-8").write("\n".join(log))
