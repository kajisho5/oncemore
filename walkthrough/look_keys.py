"""矢印キーで飛ばされるボタン（2.4.1）を、アプリの画面で確かめる（一時的なブランチだけ）。

    python look_keys.py <oncemore-core> <project> <out>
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
    open(os.path.join(OUT, "keys.log"), "w", encoding="utf-8").write("\n".join(log))


def read():
    return json.load(open(f, encoding="utf-8"))


def write(p):
    json.dump(p, open(f, "w", encoding="utf-8"), ensure_ascii=False)


p = read()
p["menus"] = p["menus"][:1]        # （表紙のメニュー。これがあると、チャプターメニューに BACK が付く）
p["titles"] = p["titles"][:1]
t = p["titles"][0]
t.update(name="架空バンド 冬のライブ", chapters=[{"time": 2 * i, "name": f"架空の曲 {i + 1}"} for i in range(10)], auto_chapter_menu=True)
t.pop("end_action", None)
write(p)

with sync_playwright() as pw:
    browser = pw.webkit.launch()

    def start():
        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="ja-JP", device_scale_factor=2)
        page.on("pageerror", lambda e: say("ERROR", e))
        page.on("dialog", lambda d: d.accept())
        server = test_gui.GuiServer(PROJECT, CORE)
        page.goto(f"{server.base}/#token={server.app.token}")
        page.wait_for_function("() => typeof S === 'object' && S.engine === 'rust' && S.project")
        page.evaluate("() => { LANG = 'ja'; renderAll(); }")
        return server, page

    def saved(page):
        page.wait_for_function("() => S.saveState === 'saved' && !S.saveTimer")

    def shot(page, name):
        page.mouse.move(5, 5)
        page.wait_for_timeout(900)
        page.screenshot(path=os.path.join(OUT, name + ".png"))
        say("picture", name)

    def nav(page):
        return page.evaluate("Object.fromEntries((curMenu()?.buttons || []).filter((b) => b.nav).map((b) => [b.label, b.nav]))")

    # 1. チャプターメニューを通常のメニューに変換する
    server, page = start()
    page.wait_for_function("() => generatedMenus().length === 2")
    say("pages", page.evaluate("generatedMenus().map((g) => g.id)"))
    page.evaluate("() => { const g = generatedMenus()[1]; select('menu', g.id); }")
    page.wait_for_timeout(1500)
    convert = page.get_by_role("button", name="通常のメニューに変換…")
    say("convert buttons:", convert.count())
    if not convert.count():
        page.evaluate("() => convertChapterMenu('t1')")
    else:
        convert.first.click()
    page.wait_for_function("() => S.project.menus?.length === 3")
    saved(page)
    server.close()
    page.close()

    # 2. 2.4.0 までで作ったのと同じ形：BACK と前のページのボタンの間に、行き先を持たないボタンがある
    p = read()
    last = p["menus"][-1]
    say("row:", [(b["id"], b["label"], b["x"], b["y"], b.get("nav")) for b in last["buttons"] if b.get("nav")])
    row = sorted((b for b in last["buttons"] if b.get("nav")), key=lambda b: b["x"])
    back, prev = row[0], row[-1]
    added = {k: v for k, v in prev.items() if k != "nav"}
    added.update(id="button7", label="PREV", x=(back["x"] + prev["x"]) // 2)
    prev["label"] = "NEXT"
    last["buttons"].append(added)
    p["disc"]["first_play"] = "menu:" + last["id"]
    write(p)
    ID = last["id"]

    def walk(page, name):
        """ディスクを試す画面で、右と左を押したときに選ばれるボタン。"""
        page.locator("#tool-preview").click()
        page.locator("#sim-screen[data-menu='%s']" % ID).wait_for(timeout=60000)
        now = lambda: page.locator("#sim-status").inner_text().split("\n")[0].split(" · ")[1]   # noqa: E731
        page.locator("#sim-screen").focus()
        for _ in range(8):
            if now() == "BACK":
                break
            page.keyboard.press("ArrowDown")
            page.wait_for_timeout(500)
        for key in ("ArrowRight", "ArrowLeft"):
            seen = [now()]
            for _ in range(3):
                page.keyboard.press(key)
                page.wait_for_timeout(500)
                seen.append(now())
            say(name, key, " → ".join(seen))
        shot(page, name)
        page.get_by_title("プレビューを閉じる").click()

    server, page = start()
    page.wait_for_function("() => S.project.menus?.length === 3")
    page.evaluate("(id) => select('menu', id)", ID)
    page.locator("#assistant .as-text", has_text="矢印キー").wait_for(timeout=60000)
    say("says:", page.locator("#assistant").inner_text().replace("\n", " | "))
    say("warnings:", page.locator("#st-warnings").inner_text())
    say("nav:", json.dumps(nav(page), ensure_ascii=False))
    shot(page, "a-said")
    page.locator("#st-warnings").click()
    page.wait_for_timeout(500)
    say("the box:", page.locator("#modal").inner_text().replace("\n", " | ")[:600])
    shot(page, "b-warnings")
    page.keyboard.press("Escape")
    walk(page, "c-before")
    page.evaluate("(id) => select('menu', id)", ID)
    page.get_by_role("button", name="並び順につなぐ").click()
    page.wait_for_function("() => curMenu().buttons.at(-1).nav")
    say("after:", page.locator("#assistant").inner_text().replace("\n", " | "))
    say("nav:", json.dumps(nav(page), ensure_ascii=False))
    shot(page, "d-joined")
    saved(page)
    walk(page, "e-after")
    # 3. 取り消す → 知らせが戻る
    page.evaluate("(id) => { select('menu', id); undo(); }", ID)
    page.locator("#assistant .as-text", has_text="矢印キー").wait_for(timeout=60000)
    say("undone:", json.dumps(nav(page), ensure_ascii=False))
    # 4. これから足すボタン：足したボタンを消してから、BACK を Alt を押しながらドラッグして複製する
    page.locator(".stage .el.button", has_text="PREV").click()
    page.keyboard.press("Delete")
    page.wait_for_function("() => !curMenu().buttons.some((b) => b.label === 'PREV')")
    say("deleted:", json.dumps(nav(page), ensure_ascii=False))
    r = page.locator(".stage .el.button", has_text="NEXT").bounding_box()
    b = page.locator(".stage .el.button", has_text="BACK").bounding_box()
    x, y = r["x"] + r["width"] / 2, r["y"] + r["height"] / 2
    page.keyboard.down("Alt")
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move((x + b["x"]) / 2 + 30, y, steps=10)
    page.mouse.up()
    page.keyboard.up("Alt")
    page.wait_for_function("() => curMenu().buttons.filter((b) => b.label === 'NEXT').length === 2")
    say("copied:", page.evaluate("JSON.stringify(curMenu().buttons.filter((b) => b.nav).map((b) => [b.id, b.label, b.x, b.nav]))"))
    page.wait_for_timeout(1500)
    say("said now:", page.locator("#assistant .as-text", has_text="矢印キー").count())
    shot(page, "f-copied")
    saved(page)
    server.close()
    browser.close()
