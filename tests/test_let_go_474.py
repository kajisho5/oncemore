"""What is dragged goes where it is let go, whatever moves the browser left out (DECISIONS §474)."""

import glob
import os
import re
import shutil
import tempfile
import unittest

from tests import test_gui
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "oncemore", "gui", "static")

# pressed on one thing and let go on another, with no move between (WebKit joins
# the moves of a quick drag, and the last one can be missing)
LET_GO = """([from, to]) => {
  const at = (q) => { const r = document.querySelector(q).getBoundingClientRect(); return { clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 }; };
  const say = (el, kind, where) => el.dispatchEvent(new PointerEvent(kind, { bubbles: true, cancelable: true, button: 0, buttons: 1, pointerId: 1, isPrimary: true, ...where }));
  const end = at(to);
  say(document.querySelector(from), "pointerdown", at(from));
  say(document.elementFromPoint(end.clientX, end.clientY), "pointerup", end);
}"""


class TestWebKitWords(unittest.TestCase):
    def test_no_text_is_selected_in_webkit_either(self):
        # (WebKit, the Mac app's engine, knows user-select by its own name only)
        for path in glob.glob(os.path.join(STATIC, "*.css")):
            with open(path, encoding="utf-8") as f:
                css = f.read()
            for m in re.finditer(r"(?<![-\w])user-select: *([a-z]+);", css):
                rule = css[css.rfind("{", 0, m.start()):css.find("}", m.end())]
                self.assertIn(f"-webkit-user-select: {m[1]};", rule, os.path.basename(path) + rule[:80])


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestLetGo(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-letgo-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.server = test_gui.GuiServer(self.dir)
        self.addCleanup(self.server.close)
        self.server.call("/api/new", "POST", {"sample": True})

    def test_the_pick_whip_a_row_and_a_route(self):
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page(viewport={"width": 1500, "height": 950}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.server.base}/#token={self.server.app.token}")
            until(page, "S.project && S.project.menus.length > 0")
            # the pick whip of a button's link, let go on a title of the Project panel
            page.evaluate("select('menu', 'main')")
            page.evaluate("S.element = { kind: 'button', i: 0 }; S.sels = [S.element]; renderMain(); renderInspector()")
            page.locator("#inspector [data-whip=action]").wait_for()
            page.evaluate("S.project.menus[0].buttons[0].action = 'stop'")
            page.evaluate(LET_GO, ["#inspector [data-whip=action]", ".nav-item[data-view=title][data-id=t2]"])
            self.assertEqual(page.evaluate("S.project.menus[0].buttons[0].action"), "title:t2")
            # a route's arrow, let go on another button
            page.evaluate("S.showRouting = true; renderMain()")
            page.locator(".stage .route-hit").first.wait_for(state="attached")
            hit = page.evaluate("document.querySelector('.stage .route-hit').dataset.hit.split(':')")
            ids = page.evaluate("S.project.menus[0].buttons.map((b) => b.id)")
            to = next(i for i, b in enumerate(ids) if b != hit[0]
                      and page.evaluate("([a, d, b]) => (S.project.menus[0].buttons.find((x) => x.id === a).nav || {})[d] !== b", [hit[0], hit[1], b]))
            page.evaluate(LET_GO, [".stage .route-hit", f".stage .el.button[data-i='{to}']"])
            self.assertEqual(page.evaluate("([a, d]) => S.project.menus[0].buttons.find((x) => x.id === a).nav?.[d]", hit), ids[to])
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
