"""What WebKit, the Mac app's engine, does otherwise than Chromium, and what the page does about it (DECISIONS §507).

These run in both. Where Chromium cannot show the fault (there a press after a drag comes whole, and a drop is given
whatever it says it is), the test sends what the Mac app's web view was seen to send, or asks for what it needs.
"""
import os
import re
import shutil
import sys
import tempfile
import unittest

from tests import test_gui
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# a press as WebKit sends the first one after a drag of the browser's own: a move whose button
# went down, then the mousedown, and no pointerdown
PRESS = """(q) => {
  const el = document.querySelector(q), r = el.getBoundingClientRect(), at = { clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, bubbles: true, cancelable: true, composed: true };
  const point = (kind, buttons) => el.dispatchEvent(new PointerEvent(kind, { ...at, button: 0, buttons, pointerId: 1, pointerType: "mouse", isPrimary: true }));
  point("pointermove", 1); el.dispatchEvent(new MouseEvent("mousedown", { ...at, button: 0, buttons: 1 })); point("pointerup", 0);
}"""

# what a drag of the browser's comes to in the page: each step, where, and on what
HEARD = """() => { window.__heard = [];
  for (const k of ["pointerdown", "dragstart", "drop", "dragend", "pointerup"]) addEventListener(k, (e) => {
    const el = e.target.closest?.("[data-i], [data-link], [data-id], [data-media], [id]"), d = el?.dataset || {};
    __heard.push(`${k} ${e.clientX | 0},${e.clientY | 0} ${d.i ?? d.link ?? d.id ?? d.media ?? el?.id}`);
  }, true);
}"""


def read(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


class TestWhatTheMacAppGives(unittest.TestCase):
    def test_no_question_the_web_view_does_not_show(self):
        # (its prompt() answers null at once and shows nothing: what asked with it was dead in the app)
        js, swift = read("oncemore", "gui", "static", "app.js"), read("macos", "Oncemore", "main.swift")
        used = {k for k in ("alert", "confirm", "prompt") if re.search(rf"(?<![\w.$]){k}\((?!\))", js)}
        shown = {k for k, panel in (("alert", "Alert"), ("confirm", "Confirm"), ("prompt", "TextInput")) if f"runJavaScript{panel}Panel" in swift}
        self.assertLessEqual(used, shown)

    def test_no_drop_says_link(self):
        js = read("oncemore", "gui", "static", "app.js")
        says = [re.findall(r'"(\w+)"', x) for x in re.findall(r"\.dropEffect = ([^;]+);", js)]
        self.assertGreater(len(says), 2)
        for words in says:
            self.assertLessEqual(set(words), {"copy", "move"})


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestInThePage(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-webkit-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.server = test_gui.GuiServer(self.dir)
        self.addCleanup(self.server.close)
        self.server.call("/api/new", "POST", {"sample": True})

    def open(self, p):
        browser = test_gui.TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1600, "height": 1000}, locale="en-US")
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        # (a question of the browser's own is none of these tests')
        page.on("dialog", lambda d: (self.errors.append(f"{d.type}: {d.message}"), d.dismiss()))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(page, "S.project && S.project.menus.length > 0")
        page.evaluate("select('menu', 'main')")
        page.locator(".stage .el.button[data-i='2']").wait_for()
        return browser, page

    def test_the_first_press_after_a_drag(self):
        with sync_playwright() as p:
            browser, page = self.open(p)
            page.evaluate("() => { window.__downs = 0; addEventListener('pointerdown', () => { __downs += 1; }); }")
            button = lambda i: page.locator(f".stage .el.button[data-i='{i}']")
            page.locator(".nav-item[data-view=title][data-id=t2]").drag_to(button(0))
            until(page, "S.project.menus[0].buttons[0].action === 'title:t2' && S.element?.i === 0")
            page.evaluate("__downs = 0")
            button(1).click()
            self.assertEqual(page.evaluate("[S.element?.i, __downs]"), [1, 1])
            # as WebKit sends it, for the engine that does not
            page.evaluate(PRESS, ".stage .el.button[data-i='2']")
            self.assertEqual(page.evaluate("[S.element?.i, __downs]"), [2, 2])
            # the mouse moved while it is held is no second press
            b = button(1).bounding_box()
            page.mouse.move(b["x"] + 6, b["y"] + 6)
            page.mouse.down()
            page.mouse.move(b["x"] + 30, b["y"] + 16, steps=5)
            page.mouse.up()
            self.assertEqual(page.evaluate("[S.element?.i, __downs]"), [1, 3])
            self.assertEqual(self.errors, [])
            browser.close()

    def test_native_drag_keeps_the_source_until_dragend(self):
        with sync_playwright() as p:
            browser, page = self.open(p)
            page.evaluate("select('title','t1'); select('menu','main')")
            page.click("#left-tabs [data-lt=timelines]")
            until(page, "!hand.free")
            # At the handover to a native drag the browser cancels the pointer,
            # even though the user still holds the row. Queue a redraw as an API reply would.
            state = page.locator(".crow[data-link='chapter:t1:2']").evaluate("""async el => {
              const fire = type => el.dispatchEvent(new PointerEvent(type, {bubbles:true, button:0, isPrimary:true}));
              fire("pointerdown");
              el.dispatchEvent(new DragEvent("dragstart", {bubbles:true, cancelable:true, dataTransfer:new DataTransfer()}));
              const redraw = letGo().then(renderSidebar);
              fire("pointercancel");
              // Run after the event handler's queued release, before the drop.
              await new Promise(resolve => setTimeout(resolve, 0));
              const held = el.isConnected && !!hand.free;
              el.dispatchEvent(new DragEvent("dragend", {bubbles:true}));
              await redraw;
              return [held, !hand.free, !el.isConnected];
            }""")
            self.assertEqual(state, [True, True, True])
            self.assertEqual(self.errors, [])
            browser.close()

    def test_every_drag_is_one_the_mac_app_lets_drop(self):
        with sync_playwright() as p:
            browser, page = self.open(p)
            # (heard at the window, after what takes the drop has said what it is)
            page.evaluate("() => { window.__said = []; addEventListener('dragover', (e) => { if (e.defaultPrevented) __said.push(e.dataTransfer.dropEffect); }); }")
            page.evaluate(HEARD)
            page.evaluate("commit((p) => { p.playlists = [{ id: 'best', name: 'Best', items: ['t1'] }]; })")
            row = lambda view, name: page.locator(f".nav-item[data-view={view}][data-id={name}]")
            button = lambda i: page.locator(f".stage .el.button[data-i='{i}']")
            n = page.evaluate("S.project.menus[0].buttons.length")
            wide = page.locator("#stage").bounding_box()["width"]

            def dragged(source, target, done, **at):
                target.wait_for()            # (what an answer draws waits while the mouse is held: it has to be there before)
                for last in (False, True):
                    page.evaluate("__said = []; __heard = []")
                    source.drag_to(target, **at)
                    if last or page.evaluate("__heard.some((x) => x.startsWith('dragstart'))"):
                        break
                    print("the browser began no drag, asked again:", page.evaluate("__heard"), file=sys.stderr)
                try:
                    until(page, done)
                except AssertionError as e:      # (seen once, on Ubuntu: what the page heard tells why; §565)
                    raise AssertionError(f"{e}; the page heard {page.evaluate('__heard')}, "
                                         f"the buttons do {page.evaluate('S.project.menus[0].buttons.map((b) => b.action)')}") from None
                self.assertLessEqual(set(page.evaluate("__said")), {"copy", "move"}, done)
                self.assertTrue(page.evaluate("__said.length"), done)
            dragged(row("title", "t2"), button(0), "S.project.menus[0].buttons[0].action === 'title:t2'")
            dragged(row("playlist", "best"), button(1), "S.project.menus[0].buttons[1].action === 'playlist:best'")
            dragged(row("menu", "chapters"), page.locator("#stage"), f"S.project.menus[0].buttons[{n}]?.action === 'menu:chapters'", target_position={"x": wide - 40, "y": 30})
            dragged(page.locator(".media-item[data-media='media/sample_b.mp4']"), page.locator("#stage"), f"S.project.menus[0].buttons.length === {n + 2}", target_position={"x": wide - 60, "y": 80})
            page.evaluate("select('title', 't1')")
            page.evaluate("select('menu', 'main')")
            page.click("#left-tabs [data-lt=timelines]")
            dragged(page.locator(".crow[data-link='chapter:t1:2']"), button(2), "S.project.menus[0].buttons[2].action === 'chapter:t1:2'")
            page.click("#left-tabs [data-lt=project]")
            page.evaluate("select('flow')")
            dragged(row("title", "t2"), page.locator("#flow g.node[data-node=fp]"), "S.project.disc.first_play === 'title:t2'")
            self.assertEqual(self.errors, [])
            browser.close()

    def test_where_there_is_no_chapter_to_go_to(self):
        with sync_playwright() as p:
            browser, page = self.open(p)
            page.evaluate("select('title', 't1')")
            until(page, "S.titleSeek && document.querySelector('#mon-next')")
            after, start = "There is no chapter point after the playhead.", "The playhead is at the start."
            self.assertGreater(page.evaluate("chaptersOf(curTitle()).length"), 1)

            def said(press, words):
                page.evaluate("S.pasteNote = null; renderStatus()")
                press()
                self.assertEqual(page.evaluate("S.pasteNote"), words)
                if words:
                    self.assertIn(words, page.locator("#statusbar").inner_text())
            said(lambda: page.click("#mon-prev"), start)
            for _ in range(page.evaluate("chaptersOf(curTitle()).length") - 1):
                said(lambda: page.click("#mon-next"), None)
            self.assertEqual(page.evaluate("S.playhead.t1"), page.evaluate("chaptersOf(curTitle()).at(-1)"))
            said(lambda: page.click("#mon-next"), after)
            said(lambda: page.keyboard.press("PageDown"), after)
            said(lambda: page.keyboard.press("PageUp"), None)
            self.assertEqual(self.errors, [])
            browser.close()

    def test_a_new_name_is_asked_for_in_the_page(self):
        with sync_playwright() as p:
            browser, page = self.open(p)
            page.evaluate("runCommand('save_project_template')")
            page.fill("#ptpl-name", "Recital")
            page.click("#ptpl-ok")
            until(page, "S.projectTemplates?.length === 1")
            page.keyboard.press("Escape")
            page.evaluate("runCommand('win_library')")
            name = lambda: page.locator("#library .lib-item.utpl b").first.inner_text()
            # the name it has stands there, chosen whole: typed over, and Return
            for keys, now in (("Escape", "Recital"), ("Concert", "Concert"), ("", "Concert"), ("Autumn", "Autumn")):
                was = name()
                page.click("#library [data-ptpl-ren]")
                page.locator("#ask-text").wait_for()
                self.assertEqual(page.evaluate("[document.activeElement.id, getSelection().toString()]"), ["ask-text", was])
                if keys == "Escape":
                    page.keyboard.press("Escape")
                elif not keys:                    # (nothing is no name)
                    page.fill("#ask-text", "")
                    page.click("#ask-ok")
                elif keys == "Concert":
                    page.keyboard.type(keys)
                    page.keyboard.press("Enter")
                else:
                    page.keyboard.type(keys)
                    page.click("#ask-ok")
                page.locator("#ask-text").wait_for(state="hidden")
                until(page, f"document.querySelector('#library .lib-item.utpl b')?.textContent === '{now}'")
            page.click("#library [data-ptpl-ren]")
            page.click("#ask-no")
            self.assertEqual(name(), "Autumn")
            # and the look of a text, saved under a name
            page.locator(".stage .el.text").first.click()
            page.click("#library #save-style:enabled")
            page.fill("#ask-text", "Big title")
            page.click("#ask-ok")
            page.locator("#library [data-ustyle=big_title]", has_text="Big title").wait_for()
            self.assertEqual(self.errors, [])
            browser.close()

    def test_the_times_have_room_for_the_mac_s_figures(self):
        with sync_playwright() as p:
            browser, page = self.open(p)
            page.evaluate("select('title', 't1')")
            until(page, "document.querySelectorAll('.tl-tcs .tc-amber').length === 2 && !!document.querySelector('#tc-input')")
            page.click("#left-tabs [data-lt=timelines]")
            page.locator(".crow").first.wait_for()
            # (San Francisco's figures of one width are 0.618 of their size wide; another machine's are narrower)
            page.add_style_tag(content=".mono, .tc-amber { letter-spacing: calc(0.618em - 1ch); }")
            # of each: how much wider the text is than the place it is seen in
            over = page.evaluate("""() => {
              const cut = (el) => { let far = -Infinity; const r = document.createRange(); r.selectNodeContents(el); const t = r.getBoundingClientRect();
                for (let x = el; x && x !== document.body; x = x.parentElement) if (getComputedStyle(x).overflowX !== "visible") far = Math.max(far, t.right - x.getBoundingClientRect().right); return far; };
              const field = document.querySelector("#tc-input"), box = document.querySelector(".tl-tcs");
              return { monitor: field.scrollWidth - field.clientWidth, timeline: box.scrollWidth - box.clientWidth,
                chapters: Math.max(...[...document.querySelectorAll(".crow .c-type")].map(cut)) }; }""")
            for what, n in over.items():
                self.assertLessEqual(n, 0, over)
            self.assertEqual(self.errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
