"""返信の下書きに書いた手順を、書いてある言葉だけを頼りに、本物のブラウザで最初から最後まで通す。

欄やボタンは、画面に見えている日本語の名前で探し、マウスとキーボードで操作する。アプリの関数や id は、
操作には使わない（記録のために状態を読むことだけはする）。素材と名前はすべて架空。

    python run.py <oncemore-core> <static> <ffmpeg> <ffprobe> <out> <browser> <通すもの>
"""
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
CORE, STATIC, FFMPEG, FFPROBE, OUT, BROWSER, ONLY = sys.argv[1:8]
OUT = os.path.abspath(OUT)
os.makedirs(OUT, exist_ok=True)
ENV = dict(os.environ, ONCEMORE_GUI_STATIC=STATIC, ONCEMORE_FFMPEG=FFMPEG, ONCEMORE_FFPROBE=FFPROBE,
           ONCEMORE_CONFIG=os.path.join(OUT, f"config-{BROWSER}-{ONLY}"), ONCEMORE_UPDATE_AT_START="0")


# ---- 出発点 ------------------------------------------------------------------

def project(kind, fmt, normal):
    disc = {"label": "SAMPLE_STAGE", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:menu1", "font": None}      # （名前なし：見出しは MY DISC のまま）
    if fmt == "bluray":
        disc["format"] = "bluray"
    else:
        disc["target"] = "DVD5"
    # いまのメニュー：小さいサムネと、下線付きの大きい文字
    play = {"id": "b1", "label": "PLAY", "x": 510, "y": 252, "size": 36, "underline": True, "action": "title:t1",
            "thumbnail": {"x": 470, "y": 150, "w": 168, "h": 96}}
    making = {"id": "b2", "label": "MAKING", "x": 432, "y": 352, "size": 24, "underline": True, "action": "title:t2"}
    menu = {"id": "b3", "label": "MENU", "x": 432, "y": 388, "size": 32, "underline": True, "color": "#FFD400", "action": "menu:chapters"}
    if kind == "tried":          # 試して止まった状態：サムネを大きくし、文字をその下の1列に離した
        play.update(x=384, y=318, size=26, thumbnail={"x": 340, "y": 84, "w": 330, "h": 200})
        making.update(x=462, y=318, size=26)
        menu.update(x=576, y=316, size=30)
    m = {"id": "menu1", "background": "media/background.png", "background_color": "#0B1A2E",
         "highlight_color": "#FFD400", "select_color": "#FF5A00",
         "texts": [{"text": "MY DISC", "x": 84, "y": 60, "size": 44, "shadow": "#000000AA"}],
         "buttons": [play, making, menu]}
    if normal:
        m["normal_color"] = "#FFFFFF"
    if kind == "lines":          # 下線が文字の設定ではなく、ハイライトの下線（通常時の色）で出ている場合。太字も付いている
        play.update(x=384, y=318, size=26, thumbnail={"x": 340, "y": 84, "w": 330, "h": 200})
        making.update(x=462, y=318, size=26)
        menu.update(x=576, y=316, size=30)
        for b in m["buttons"]:
            del b["underline"]
            b["bold"] = True
    return {"version": 1, "disc": disc,
            "titles": [{"id": "t1", "name": "PLAY", "source": "media/stage.mp4", "chapters": ["00:00:00", "00:00:08", "00:00:16"],
                        "end_action": "menu:menu1", "auto_chapter_menu": {"id": "chapters", "back": "menu:menu1"}},
                       {"id": "t2", "name": "MAKING", "source": "media/making.mp4", "chapters": [0], "end_action": "menu:menu1"}],
            "menus": [m]}


# ---- 見えている名前で探す ----------------------------------------------------

FIND = r"""
([name, under, after]) => {
  const panel = document.querySelector("#inspector");
  const seen = (e) => e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden";
  const say = (e) => (e?.innerText || "").replace(/\s+/g, " ").trim();
  const nodes = [...panel.querySelectorAll("h2, h3, label")].filter(seen);
  const title = (l) => {                       // その欄の、画面に見えている名前
    const box = l.querySelector(":scope > input[type=checkbox]");
    if (box) return say(l);
    const s = l.querySelector(":scope > span:first-child");
    return s ? say(s).replace(/[◎:：]\s*$/, "").trim() : say(l);
  };
  let head = "", go = !after;
  for (const n of nodes) {
    if (n.tagName !== "LABEL") { head = say(n); if (under && !after) go = head.startsWith(under); continue; }
    if (n.querySelector("label")) { if (after && title(n) === after) go = true; if (!title(n)) continue; }
    if (after && title(n) === after) { go = true; if (name !== after) continue; }
    if (under && !after && !head.startsWith(under)) continue;
    if (!go) continue;
    if (title(n) === name) return n.querySelector("input:not([type=checkbox]), select, textarea, input");
  }
  return null;
}
"""
NAMES = r"""
() => [...document.querySelectorAll("#inspector h2, #inspector h3, #inspector label")].filter((e) => e.getClientRects().length)
  .map((e) => (e.tagName === "LABEL" ? "  " : "■ ") + (e.innerText || "").replace(/\s+/g, " ").trim().slice(0, 60))
"""
STATE = r"""
() => { const m = S.project.menus[0]; return { texts: (m.texts || []).map((t) => t.text), shapes: m.shapes || [], normal: m.normal_color || null,
  highlight: m.highlight_color, width: m.highlight_width || null,
  buttons: m.buttons.map((b) => ({ label: b.label, x: b.x, y: b.y, size: b.size, thumb: b.thumbnail || null, area: b.highlight_area || null, underline: !!b.underline })) }; }
"""


class Walk:
    def __init__(self, page, folder, name):
        self.page, self.folder, self.name = page, folder, name
        self.dir = os.path.join(OUT, f"{BROWSER}-{name}")
        os.makedirs(self.dir, exist_ok=True)
        self.n, self.log, self.missing = 0, [], []

    def shot(self, what):
        self.page.wait_for_timeout(900)            # （画面の描き直しと、重なりの赤枠を待つ）
        self.n += 1
        self.page.screenshot(path=os.path.join(self.dir, f"{self.n:02d}-{what}.jpg"), type="jpeg", quality=84)
        s = {"step": what, "state": self.page.evaluate(STATE), "red": self.page.locator("#stage .overlap").count(),
             "bar": self.page.locator("#statusbar").inner_text().replace("\n", " ")[:120]}
        self.log.append(s)
        print(f"[{self.name}] {self.n:02d} {what}: 赤枠 {s['red']} | {s['bar']}")
        for b in s["state"]["buttons"]:
            print("     ", b["label"], (b["x"], b["y"]), "サムネ", b["thumb"], "図形", b["area"])

    def field(self, name, under="", after=""):
        h = self.page.evaluate_handle(FIND, [name, under, after]).as_element()
        where = f"{name}" + (f"（{under} の下）" if under else "") + (f"（{after} のあと）" if after else "")
        if h is None:
            self.missing.append(where)
            print("  !! 見つからない:", where, "\n", "\n".join(self.page.evaluate(NAMES)))
            raise SystemExit(f"見つからない: {where}")
        return h

    def number(self, name, value, **where):
        h = self.field(name, **where)
        h.scroll_into_view_if_needed()
        h.click(click_count=3)
        self.page.keyboard.press("Meta+A" if sys.platform == "darwin" else "Control+A")
        self.page.keyboard.type(str(value))
        self.page.keyboard.press("Tab")
        self.page.wait_for_timeout(260)
        now = self.field(name, **where).input_value()
        if now != str(value):
            print(f"  ** {name}{where} に {value} と入れたら {now} になった")
        return now

    def tick(self, name, on, **where):
        h = self.field(name, **where)
        h.scroll_into_view_if_needed()
        if h.is_checked() != on:
            h.click()
        self.page.wait_for_timeout(260)

    def choose(self, name, words, **where):
        h = self.field(name, **where)
        h.scroll_into_view_if_needed()
        opts = h.evaluate("(s) => [...s.options].map((o) => o.text)")
        hit = [o for o in opts if words in o]
        if len(hit) != 1:
            self.missing.append(f"{name} の {words}")
            raise SystemExit(f"{name} に「{words}」が {len(hit)} 個: {opts}")
        print(f"      {name} で選んだ表示: {hit[0]}")
        h.select_option(label=hit[0])
        self.page.wait_for_timeout(300)

    def colour(self, name, value, **where):
        h = self.field(name, **where)
        h.scroll_into_view_if_needed()
        kind = h.get_attribute("type")
        assert kind == "color", (name, kind)
        h.fill(value)
        self.page.wait_for_timeout(300)

    def words(self, text, shift=False):
        """メニューの上の文字をクリックする"""
        e = self.page.locator("#stage").get_by_text(text, exact=True).first
        e.click(modifiers=["Shift"] if shift else [])
        self.page.wait_for_timeout(350)

    def menu(self, top, item):
        self.page.get_by_text(top, exact=True).first.click()
        self.page.wait_for_timeout(250)
        self.page.get_by_text(item, exact=True).first.click()
        self.page.wait_for_timeout(500)

    def heading(self):
        return self.page.locator("#inspector h2").first.inner_text()

    # ---- 下書きの手順 ----
    def go(self, order=("幅", "高さ", "X", "Y"), save_as=False, bold=True):
        p = self.page
        self.shot("00-はじめ")
        # はじめの状態で試すと、エラーになるか
        self.menu("ファイル", "ディスクを試す（プロジェクトプレビュー）")
        p.wait_for_timeout(2500)
        self.first_try = p.locator("#pv-body").inner_text()[:300].replace("\n", " ")
        self.shot("00-はじめのまま試す")
        print("   はじめの試し:", self.first_try)
        p.keyboard.press("Escape")
        p.wait_for_timeout(600)

        if save_as:
            self.menu("ファイル", "別名で保存…")
            self.shot("00-別名で保存の画面")
            self.save_box = p.locator("#modal").inner_text()[:400]
            print("   別名で保存:", self.save_box.replace("\n", " / "))
            p.locator("#modal button.primary").last.click()
            p.wait_for_timeout(2500)
            self.shot("00-別名で保存のあと")
            print("   いまのフォルダー:", p.evaluate("S.dir"))

        # 1. 「MY DISC」をクリックして、いちばん下の「削除」を押す
        self.words("MY DISC")
        last = p.locator("#inspector button:visible").last.inner_text().strip()
        print("   いちばん下のボタン:", last)
        assert last == "削除", last
        p.locator("#inspector").get_by_role("button", name="削除", exact=True).click()
        self.shot("01-MY-DISCを削除")

        # 2. 3つ選んで、まとめて変える
        self.words("PLAY")
        self.words("MAKING", shift=True)
        self.words("MENU", shift=True)
        print("   見出し:", self.heading())
        self.shot("02-3つ選んだところ")
        self.names_3 = p.evaluate(NAMES)
        print("\n".join("      " + x for x in self.names_3))
        self.number("サイズ", 22)
        self.colour("色", "#ffffff")
        self.choose("フォント", "OncemoreArchivo-Medium")
        self.number("文字間隔", 2)
        if bold:
            self.tick("太字", False)
        self.tick("下線", False)
        self.choose("ハイライト", "描いた図形")
        self.shot("02-まとめて変えたあと")

        # 3. 1つずつ、文字の位置と、図形の大きさと位置
        rows = [("PLAY", 362, 342, dict(幅=88, 高さ=36, X=346, Y=332)), ("MAKING", 448, 342, dict(幅=108, 高さ=36, X=440, Y=332)),
                ("MENU", 569, 342, dict(幅=88, 高さ=36, X=558, Y=332))]
        for label, x, y, shape in rows:
            self.words(label)
            if label == "PLAY":
                self.names_1 = p.evaluate(NAMES)
                print("\n".join("      " + v for v in self.names_1))
            self.number("X", x)
            self.number("Y", y)
            self.shot(f"03-{label}-文字の位置を入れたところ")
            self.tick("塗りつぶし", False, after="ハイライト")
            for k in order:
                self.number(k, shape[k], after="ハイライト")
            self.shot(f"03-{label}-図形まで入れたところ")

        # 4. サムネイル
        self.words("PLAY")
        for k, v in (("X", 354), ("Y", 102), ("幅", 288), ("高さ", 192)):
            self.number(k, v, under="サムネイル")
        self.shot("04-サムネイル")

        # 5. 斜線入りの四角（＋長方形）
        b = p.locator("#tools").get_by_title("＋長方形")
        p.locator("#tools").screenshot(path=os.path.join(self.dir, "05-上に並ぶボタン.png"))
        b.click()
        p.wait_for_timeout(500)
        self.shot("05-長方形を足したところ")
        print("   はじめの不透明度:", self.field("不透明度").input_value(), "塗り:", self.field("塗り").input_value())
        self.names_rect = p.evaluate(NAMES)
        print("\n".join("      " + v for v in self.names_rect))
        for k, v in (("X", 352), ("Y", 100), ("幅", 292), ("高さ", 196)):
            self.number(k, v)
        self.colour("塗り", "#dcebff")
        r = self.field("不透明度")
        r.scroll_into_view_if_needed()
        box = r.bounding_box()
        p.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        p.mouse.down()
        p.mouse.move(box["x"] + box["width"] + 20, box["y"] + box["height"] / 2, steps=8)
        p.mouse.up()
        p.wait_for_timeout(300)
        print("   不透明度:", self.field("不透明度").input_value())
        self.shot("05-長方形の数字と色")

        # 6. カラーセット
        self.words("PLAY")
        self.colour("選択中の色", "#9fd8ff", under="カラーセット")
        self.colour("決定時の色", "#ffffff", under="カラーセット")
        n = self.field("通常時の色", under="カラーセット").evaluate_handle("(i) => i.closest('label').querySelector('input[type=checkbox]')").as_element()
        print("   通常時の色のチェック:", n.is_checked())
        if n.is_checked():
            n.click()
            p.wait_for_timeout(300)
        self.shot("06-カラーセット")

        # 7. 何もない所 → ハイライトの太さ
        s = p.locator("#stage").bounding_box()
        p.mouse.click(s["x"] + s["width"] * 0.42, s["y"] + s["height"] * 0.93)
        p.wait_for_timeout(500)
        print("   見出し:", self.heading())
        self.number("ハイライトの太さ（px）", 2)
        self.shot("07-ハイライトの太さ")

        # 最後に試す
        self.menu("ファイル", "ディスクを試す（プロジェクトプレビュー）")
        p.wait_for_timeout(3500)
        self.keys = []
        for k in ("", "ArrowRight", "ArrowRight", "ArrowLeft", "ArrowLeft"):
            if k:
                p.keyboard.press(k)
                p.wait_for_timeout(900)
            now = p.locator("#sim-status").inner_text().split("\n")[0]
            self.keys.append((k or "はじめ", now))
            p.locator("#pv-window").screenshot(path=os.path.join(self.dir, f"08-試す-{len(self.keys)}-{k or 'start'}.png"))
        for k in self.keys:
            print("   試す:", k)
        self.shot("08-試したところ")
        p.keyboard.press("Escape")
        p.keyboard.press("Meta+s" if sys.platform == "darwin" else "Control+s")
        p.wait_for_timeout(2500)
        self.where = p.evaluate("S.dir")


def core(*a, **k):
    return subprocess.run([CORE, "cli", *a], capture_output=True, text=True, env=ENV, **k)


def walk(p, name, kind, fmt, normal, **how):
    folder = os.path.join(OUT, "projects", f"{BROWSER}-{name}")
    shutil.rmtree(folder, ignore_errors=True) if os.path.basename(os.path.dirname(folder)) == "projects" else None
    os.makedirs(os.path.join(folder, "media"))
    for f in os.listdir(os.path.join(HERE, "material")):
        shutil.copy(os.path.join(HERE, "material", f), os.path.join(folder, "media", f))
    json.dump(project(kind, fmt, normal), open(os.path.join(folder, "project.oncemore.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"\n==== {BROWSER} / {name}: はじめのチェック")
    print(core("validate", folder).stderr.strip()[:400])
    server = subprocess.Popen([CORE, "gui", folder, "--no-browser"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=ENV)
    url = None
    while not url:
        line = server.stdout.readline()
        if not line:
            raise SystemExit("アプリのサーバーが始まらない")
        m = re.search(r"http\S+", line)
        url = m and m.group(0)
    browser = getattr(p, BROWSER).launch()
    out = {"name": name, "browser": BROWSER, "version": browser.version}
    try:
        page = browser.new_page(viewport={"width": 1400, "height": 880}, locale="ja-JP")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.locator("#stage").get_by_text("PLAY", exact=True).first.wait_for(timeout=60000)
        page.wait_for_timeout(2500)
        w = Walk(page, folder, name)
        try:
            w.go(**how)
            out["done"] = True
        except BaseException as e:       # どこで止まったかを残す
            out["done"], out["stopped"] = False, repr(e)[:600]
            print("!! 止まった:", repr(e)[:600])
            page.screenshot(path=os.path.join(w.dir, "99-止まった所.png"))
        out.update(missing=w.missing, first_try=getattr(w, "first_try", ""), keys=getattr(w, "keys", []), errors=errors, log=w.log,
                   names_3=getattr(w, "names_3", []), names_1=getattr(w, "names_1", []), names_rect=getattr(w, "names_rect", []))
        folder = getattr(w, "where", folder) or folder
    finally:
        browser.close()
        server.terminate()
        server.wait(20)
    r = core("validate", folder)
    out["check"] = (r.stdout + r.stderr).strip()[:900]
    out["ok"] = r.returncode == 0
    d = json.load(open(os.path.join(folder, "project.oncemore.json"), encoding="utf-8"))
    out["menu"] = d["menus"][0]
    for b in ("b1", "b2", "b3"):
        core("preview-menu", folder, "--menu", "menu1", "--button", b, "-o", os.path.join(OUT, f"{BROWSER}-{name}", f"09-ディスクの画-{b}.png"))
    if fmt == "bluray" and out["ok"]:
        r = core("build", folder, "-o", os.path.join(OUT, "bluray-" + BROWSER), "--fast", "--try")
        out["build"] = (r.stdout + r.stderr).strip()[-300:]
    if fmt == "dvd" and out["ok"]:
        r = core("iso", folder, "-o", os.path.join(OUT, f"{BROWSER}-{name}.iso"), "--fast", "--try")
        out["build"] = (r.stdout + r.stderr).strip()[-300:]
    json.dump(out, open(os.path.join(OUT, f"{BROWSER}-{name}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("終わりのチェック:", out["ok"], "|", out["check"][:200].replace("\n", " / "))
    print("ディスク:", out.get("build", "")[-200:])
    print("ページのエラー:", errors)
    return out


WALKS = {
    "tried-dvd": lambda p: walk(p, "tried-dvd", "tried", "dvd", False, save_as=True),
    "tried-bluray": lambda p: walk(p, "tried-bluray", "tried", "bluray", True),
    "now-dvd": lambda p: walk(p, "now-dvd", "now", "dvd", False),
    "lines-dvd": lambda p: walk(p, "lines-dvd", "lines", "dvd", True),
    "lines-bluray": lambda p: walk(p, "lines-bluray", "lines", "bluray", True),
    "bold-left": lambda p: walk(p, "bold-left", "lines", "dvd", True, bold=False),               # 太字を外さないと
    "screen-order": lambda p: walk(p, "screen-order", "tried", "dvd", False, order=("X", "Y", "幅", "高さ")),
}
with sync_playwright() as p:
    r = WALKS[ONLY](p)
print("==== まとめ:", r["browser"], r["name"], "通った" if r["done"] else "止まった: " + r.get("stopped", ""), "| チェック", r["ok"], "| 見つからない", r["missing"])
sys.exit(0 if ONLY == "bold-left" or (r["done"] and r["ok"]) else 1)
