"""Not for main: what WebKit does where its run of the page tests failed."""
import sys, json
from playwright.sync_api import sync_playwright
from tests import test_classic_drag, test_classic_flow, test_easy_451, test_cm_selection_393

LOG = """() => { window.LOG = []; const t0 = performance.now();
  for (const k of ["pointerdown", "pointermove", "pointerup", "pointercancel", "lostpointercapture", "mousedown", "mousemove", "mouseup", "dragstart", "dragend", "selectstart", "contextmenu"])
    window.addEventListener(k, (e) => { const el = e.clientX != null && document.elementFromPoint(e.clientX, e.clientY);
      LOG.push([Math.round(performance.now() - t0), k, e.clientX, e.clientY, e.target?.className?.baseVal ?? e.target?.className ?? "", el ? (el.closest("[data-link],[data-node],.nav-item")?.outerHTML.slice(0, 80) || el.tagName) : "", String(getSelection()).slice(0, 30)]); }, true); }"""

def dump(page, what):
    print("##", what, flush=True)
    for x in page.evaluate("() => LOG"):
        print("  ", json.dumps(x, ensure_ascii=False), flush=True)

def drag(self):
    with sync_playwright() as p:
        browser, page, errors = self.open(p)
        page.click(".nav-item[data-view=title][data-id=t1]")
        page.click(".nav-item[data-view=menu][data-id=main]")
        page.click("#left-tabs [data-lt=timelines]")
        page.locator(".crow[data-link='chapter:t1:2']").wait_for()
        page.locator(".stage .el.button[data-i='2']").click()
        for wait in (0, 300):
            whip = page.locator("#inspector .whip[data-whip=action]")
            a, b = whip.bounding_box(), page.locator(".crow[data-link='chapter:t1:3']").bounding_box()
            print("whip", a, "row", b, flush=True)
            page.evaluate(LOG)
            page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
            page.mouse.down()
            page.mouse.move(b["x"] + 20, b["y"] + b["height"] / 2, steps=8)
            page.wait_for_timeout(wait)
            page.mouse.up()
            page.wait_for_timeout(1500)
            dump(page, f"drag, {wait} ms before the release")
            print("action", self.menu()["buttons"][2]["action"], "now", page.evaluate("S.project.menus[0].buttons[2].action"), errors, flush=True)
        for sel in (".whip", ".tl", ".crow"):
            print(sel, page.evaluate("(q) => { const e = document.querySelector(q); return e && [getComputedStyle(e).userSelect, getComputedStyle(e).webkitUserSelect]; }", sel), flush=True)
        browser.close()

def flow(self):
    with sync_playwright() as p:
        from tests.test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1800, "height": 1000}, locale="en-US")
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(".nav-item[data-view=flow]", timeout=120000)
        row = page.locator("#flow g.node[data-node='menu:main'] [data-btn='1']"); row.wait_for(timeout=60000)
        page.wait_for_timeout(1500)
        a, b = row.bounding_box(), page.locator(".nav-item[data-view=title][data-id=t1]").bounding_box()
        print("row", a, "to", b, flush=True)
        page.evaluate(LOG)
        page.mouse.move(a["x"] + 20, a["y"] + a["height"] / 2); page.mouse.down()
        for k in range(1, 11):
            page.mouse.move(a["x"] + 20 + (b["x"] + b["width"] / 2 - a["x"] - 20) * k / 10, a["y"] + a["height"] / 2 + (b["y"] + b["height"] / 2 - a["y"] - a["height"] / 2) * k / 10)
        page.mouse.up(); page.wait_for_timeout(1500)
        dump(page, "flow"); print("action", self.project()["menus"][0]["buttons"][1]["action"], flush=True)
        browser.close()

def sim(self):
    with sync_playwright() as p:
        browser, page, errors = self.open(p)
        page.on("requestfailed", lambda r: print("   failed", r.url[-90:], r.failure, flush=True))
        page.on("console", lambda m: print("   console", m.text[:200], flush=True))
        page.evaluate("""() => { window.WATCHED = []; setInterval(() => { const v = document.querySelector("#sim-screen video"), b = document.querySelector("#sim-video");
          const x = JSON.stringify([S.sel.view, S.sim?.state?.domain, S.sim?.state?.menu, S.sim?.title?.id, S.sim?.title?.chapter, !!b, b && b.offsetHeight, document.querySelector("#sim-still")?.textContent, v && [v.readyState, v.paused, v.currentTime > 0, v.error?.message], document.querySelector("#sim-screen")?.textContent.slice(0, 60)]);
          if (WATCHED.at(-1)?.[1] !== x) WATCHED.push([Math.round(performance.now()), x]); }, 30); }""")
        page.evaluate("() => { select('sim'); }")
        page.wait_for_timeout(25000)
        for x in page.evaluate("() => WATCHED"): print("  ", x, flush=True)
        print(errors, flush=True)
        browser.close()

def words(self):
    with open(self.path, encoding="utf-8") as f: data = json.load(f)
    data["titles"][0]["auto_chapter_menu"] = {"labels": False, "label_frame": "none"}
    self.s.call("/api/project", "PUT", {"project": data})
    with sync_playwright() as p:
        browser, page, errors = self.open(p, "ja-JP")
        print("inner", repr(page.inner_text("#cm-selection")), "text", repr(page.text_content("#cm-selection")), flush=True)
        browser.close()

CASES = {"drag": (test_classic_drag.TestClassicDrag, "test_chapters", drag), "flow": (test_classic_flow.TestClassicFlow, "test_flowchart", flow),
         "sim": (test_easy_451.TestEasy, "test_the_preview_plays_the_video", sim), "words": (test_cm_selection_393.TestApp, "test_without_labels", words)}
cls, name, run = CASES[sys.argv[1]]
case = cls(name); case.setUp()
try: run(case)
finally: case.doCleanups()
