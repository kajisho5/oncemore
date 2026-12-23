"""The assistant and the flowchart of menus made in pages (DECISIONS §446):
a disc as a user had it, one video with 38 chapters, a list of names in four
pages and the app's own chapter menu in five that nothing opens."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import silencechapters
from tests import test_gui

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


def until(page, js):
    """Wait for what the page states (wait_for_function's own polling
    evaluates strings, which the page's CSP refuses)."""
    for _ in range(600):
        if page.evaluate(f"() => !!({js})"):
            return
        page.wait_for_timeout(100)
    raise AssertionError(js)


def disc_in(page):
    """Wait until the Simulator has the disc. Every menu is laid out before it
    starts, and how long that takes depends on what else the computer does, so
    the wait goes by what the page says: on while it is being read, over when it
    is in or could not be. (Ten minutes are the end of a page that never says.)"""
    for _ in range(3000):
        now = page.evaluate("""() => ({ disc: !!S.sim, error: S.simError || null,
                               said: document.querySelector('#sim-screen')?.innerText ?? null })""")
        if now["error"]:
            raise AssertionError(now["error"])
        if now["disc"]:
            return
        page.wait_for_timeout(200)
    raise AssertionError(f"the disc never went in: {now['said']}")


def make_project(folder):
    media = os.path.join(folder, "media")
    os.makedirs(media, exist_ok=True)
    for name, seconds in (("show", 80), ("open", 2)):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=navy:s=160x90:r=25:d={seconds}",
                        "-c:v", "mpeg4", os.path.join(media, name + ".mp4")], check=True)
    names = [f"{i:02d}. Dance {i}" for i in range(1, 39)]
    project = {
        "version": 1,
        "disc": {"label": "SHOW", "standard": "NTSC", "aspect": "16:9", "first_play": "title:open"},
        "titles": [
            {"id": "open", "name": "Opening", "source": "media/open.mp4", "end_action": "menu:menu1"},
            {"id": "t1", "name": "The Show", "source": "media/show.mp4", "end_action": "menu:program",
             "chapters": [{"time": 2 * i, "name": n} for i, n in enumerate(names)],
             "auto_chapter_menu": {"chapters_per_page": 8}}],
        "menus": [{"id": "menu1", "buttons": [{"id": "play", "label": "PLAY", "x": 120, "y": 300, "action": "title:t1"}]},
                  *silencechapters.menu("program", "t1", names, "SHOW")],
    }
    with open(os.path.join(folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
        json.dump(project, f)


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestAssistant(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-assistant-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        make_project(self.dir)
        self.server = test_gui.GuiServer(self.dir)
        self.addCleanup(self.server.close)

    def open(self, p, width=1500):
        browser = test_gui.TestGuiBrowser.launch(None, p)
        page = browser.new_page(viewport={"width": width, "height": 900}, locale="ja-JP")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        page.locator("#assistant [data-fix]").first.wait_for(timeout=60000)
        return browser, page, errors

    def project(self, page):
        until(page, "S.saveState === 'saved'")
        with open(os.path.join(self.dir, "project.oncemore.json"), encoding="utf-8") as f:
            return json.load(f)

    def settle(self, page):
        until(page, "S.nav && S.nav.of === JSON.stringify(S.project)")

    def test_a_menu_nothing_opens_is_said_once_and_repaired(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            # five pages, one problem
            self.assertEqual(page.evaluate("S.nav.notes.filter((n) => n.code === 'nav_menu_unreached').length"), 5)
            self.assertEqual(page.evaluate("S.assistProblems.map((x) => [x.id, x.fixes])"),
                             [["chapters_t1", ["button", "menu_key", "pictures", "drop"]]])
            before = self.project(page)
            # a button on the disc's own menu, not on the list of names
            page.click("#assistant [data-fix$=':button']")
            menu = next(m for m in self.project(page)["menus"] if m["id"] == "menu1")
            self.assertEqual([b["action"] for b in menu["buttons"]], ["title:t1", "menu:chapters_t1"])
            self.assertEqual(menu["buttons"][1]["label"], "チャプター")
            self.assertGreaterEqual(abs(menu["buttons"][1]["y"] - menu["buttons"][0]["y"]), 56)
            self.settle(page)
            self.assertEqual(page.evaluate("S.nav.notes.filter((n) => n.level === 'warning')"), [])
            # now the two lists are the thing to choose between, not a warning
            self.assertEqual(page.evaluate("S.assistProblems.map((x) => [x.warn, x.fixes])"), [[False, ["pictures", "names"]]])
            page.click("#assistant [data-as=undo]")
            self.assertEqual(self.project(page), before)
            # the remote's Menu key
            page.click("#assistant [data-fix$=':menu_key']")
            self.assertEqual(self.project(page)["titles"][1]["remote_menu"], "chapters_t1")
            self.settle(page)
            self.assertEqual(page.evaluate("S.nav.notes.filter((n) => n.level === 'warning')"), [])
            self.assertEqual(errors, [])
            browser.close()

    def test_one_of_two_lists_is_kept(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.click("#assistant [data-fix$=':pictures']")
            got = self.project(page)
            self.assertEqual([m["id"] for m in got["menus"]], ["menu1"])
            self.assertEqual(got["titles"][1]["end_action"], "menu:chapters_t1")
            self.assertEqual(len(got["titles"][1]["chapters"]), 38)
            self.assertNotIn("menu:program", json.dumps(got))
            page.click("#assistant [data-as=undo]")
            self.settle(page)
            page.click("#assistant [data-fix$=':menu_key']")
            self.settle(page)
            page.click("[data-as=more]")
            page.click("#as-panel [data-fix$=':names']")
            got = self.project(page)
            self.assertNotIn("auto_chapter_menu", got["titles"][1])
            self.assertEqual(got["titles"][1]["remote_menu"], "program")
            self.assertEqual(len(got["menus"]), 5)
            self.settle(page)
            self.assertEqual(page.evaluate("[S.assistProblems.length, (S.check?.issues || []).length]"), [0, 0])
            self.assertEqual(errors, [])
            browser.close()

    def test_a_new_project_asks_for_no_way_through(self):
        path = os.path.join(self.dir, "project.oncemore.json")
        with open(path, encoding="utf-8") as f:
            project = json.load(f)
        project.update(titles=[], menus=[], disc={"label": "NEW", "standard": "NTSC", "aspect": "16:9"})
        with open(path, "w", encoding="utf-8") as f:
            json.dump(project, f)
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page()
            refused = []
            page.on("response", lambda r: r.status >= 400 and refused.append(r.url.split("?")[0]))
            page.goto(f"{self.server.base}/#token={self.server.app.token}")
            page.locator("#assistant .as-line").wait_for(timeout=60000)
            page.wait_for_timeout(1500)     # (asked half a second after an edit)
            self.assertEqual(refused, [])
            browser.close()

    def test_more_tells_the_disc_and_answers(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, 960)
            page.click("[data-as=more]")
            page.locator(".as-story li").first.wait_for()      # (it opens once the help is read)
            story = page.locator(".as-story li").all_inner_texts()
            self.assertEqual(story, ["ディスクを入れると： Opening", "終わると： menu1", "「PLAY」を押すと： The Show", "終わると： program"])
            page.fill("#as-q", "program")
            self.assertIn("program", page.locator("#as-hits li").first.inner_text())
            page.fill("#as-q", "zzzz")
            self.assertEqual(page.locator("#as-hits [data-topic]").count(), 0)
            # every task and heading the assistant names is there
            self.assertEqual(page.evaluate("""() => { const ids = helpEntries().map((x) => x.id);
                return [...Object.values(ASSIST_SCREEN), ASSIST_START].flatMap(([a, b]) => [...a.filter((x) => !GUIDE.some((g) => g.id === x)), ...b.filter((x) => !ids.includes(x))]); }"""), [])
            self.assertFalse(page.evaluate("document.documentElement.scrollWidth > innerWidth"))
            page.keyboard.press("Escape")
            self.assertEqual(page.locator("#as-panel").count(), 0)
            # put away, and kept so after a reload; the next step goes back to the Project panel
            page.click("[data-as=off]")
            until(page, "S.prefTimer === null && !document.querySelector('#assistant').innerHTML")
            page.reload()
            page.locator(".nav-item[data-id=t1]").wait_for(timeout=60000)
            self.assertTrue(page.evaluate("document.querySelector('#assistant').hidden"))
            page.evaluate("window.oncemoreCommand('assistant')")
            page.locator("#assistant .as-line").wait_for()
            self.assertEqual(errors, [])
            browser.close()

    def test_the_flowchart_draws_pages_as_one(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("window.oncemoreCommand('ws_flow')")
            page.locator("#flow svg").wait_for(timeout=60000)
            boxes = "[...document.querySelectorAll('#flow g.node')].map((g) => g.dataset.node).filter((x) => x && x.startsWith('menu:'))"
            self.assertEqual(sorted(page.evaluate(boxes)), ["menu:chapters_t1", "menu:menu1", "menu:program"])
            line = page.locator("#flow path.edge[data-from='menu:program'][data-to='title:t1']")
            self.assertEqual(line.count(), 1)
            self.assertGreaterEqual(int(line.get_attribute("data-links")), 38)
            self.assertIn("4 ページ", page.locator("#flow g.node[data-node='menu:program']").text_content())
            page.check("#flow-pages")
            until(page, boxes + ".length === 10")
            self.assertEqual(errors, [])
            browser.close()

    def test_a_menu_only_named_alike_is_its_own(self):
        with sync_playwright() as p:
            browser, page, _ = self.open(p)
            self.assertEqual(page.evaluate("""menuPages({titles: [], menus: [{id: 'top', buttons: []}, {id: 'top-2', buttons: []},
                {id: 'a', buttons: [{action: 'menu:a-2'}]}, {id: 'a-2', buttons: []}]})"""), {"a": "a", "a-2": "a"})
            browser.close()


if __name__ == "__main__":
    unittest.main()
