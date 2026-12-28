"""文字のエフェクトの画面を、本物のブラウザで見る（一時的なブランチだけ）。 python look578.py <oncemore-core> <project> <out>"""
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
m["shapes"] = [{"x": 350, "y": 98, "w": 300, "h": 204, "color": "#FFFFFF"}]
m["texts"][2].update(text="架空バンド 冬のライブ", size=22)
for i, b in enumerate(m["buttons"]):
    b.pop("highlight_area", None)
    b["highlight"] = "frame" if i else "text_frame"
json.dump(p, open(f, "w", encoding="utf-8"), ensure_ascii=False)
log = []


def say(*x):
    print(*x, flush=True)
    log.append(" ".join(map(str, x)))


browser_name = os.environ.get("ONCEMORE_TEST_BROWSER", "webkit")
with sync_playwright() as pw:
    browser = getattr(pw, browser_name).launch()
    for fmt in ("dvd", "bluray"):
        p["disc"]["format"] = fmt
        json.dump(p, open(f, "w", encoding="utf-8"), ensure_ascii=False)
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, locale="ja-JP", device_scale_factor=2)
        page.on("pageerror", lambda e: say("ERROR", e))
        page.on("dialog", lambda d: d.accept())
        server = test_gui.GuiServer(PROJECT, CORE)
        page.goto(f"{server.base}/#token={server.app.token}")
        page.wait_for_function("() => typeof S === 'object' && S.engine === 'rust' && S.project?.menus?.length === 1")
        page.evaluate("() => { LANG = 'ja'; renderAll(); }")

        def shot(name, el=None):
            page.mouse.move(5, 5)
            page.wait_for_timeout(700)
            (page.locator(el) if el else page).screenshot(path=os.path.join(OUT, f"{fmt}-{name}.png"))
            say(fmt, name)

        page.get_by_text("menu1", exact=True).first.click()
        page.locator(".stage .thumb-pv img").first.wait_for()
        # メニュー全体：ハイライトの光
        glow = page.locator("#inspector [data-k='highlight_glow']")
        glow.scroll_into_view_if_needed()
        glow.fill("14")
        glow.press("Tab")
        page.wait_for_function("() => S.project.menus[0].highlight_glow === 14")
        shot("1-menu-glow")
        for i, look in ((0, "ネオン"), (1, "ネオン"), (2, "金")):
            page.locator(".stage .el.text").nth(i).click()
            page.locator(".fx-looks").wait_for()
            page.locator(".fx-looks button", has_text=look).click()
            page.wait_for_function(f"() => S.project.menus[0].texts[{i}].glow || S.project.menus[0].texts[{i}].gradient")
        page.locator(".fx-looks").scroll_into_view_if_needed()
        shot("2-gold")
        page.locator(".stage .el.text").nth(0).click()
        page.locator(".fx-looks").scroll_into_view_if_needed()
        shot("3-neon")
        page.locator(".stage .el.button").nth(0).click()
        shot("4-button")
        page.evaluate("() => { S.element = null; S.sels = []; renderMain(); renderInspector(); }")
        shot("5-stage", "#stage")
        page.get_by_role("button", name="ディスクと同じ画で表示").click()
        page.locator(".stage img.exact").wait_for(timeout=60000)
        shot("6-disc", "#stage")
        page.wait_for_function("() => S.saveState === 'saved' && !S.saveTimer")
        server.close()
        page.close()
    browser.close()
open(os.path.join(OUT, "look578.log"), "w", encoding="utf-8").write("\n".join(log))
