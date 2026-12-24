"""Buttons and links: a press is for what it meets, a link goes where a disc can go, and the preview
shows what the disc will (DECISIONS §513)."""

import base64
import contextlib
import json
import os
import shutil
import struct
import subprocess
import tempfile
import unittest

from oncemore import project as oncemore_project
from oncemore.project import ProjectError, build_project
from tests import test_gui
from tests.pagekeys import mod
from tests.test_assistant import disc_in, until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

FILE = "project.oncemore.json"


def media(folder):
    """a recording of 24 s, two pictures of one colour each and a sound of 9 s"""
    os.makedirs(folder)
    ff = ["ffmpeg", "-v", "error", "-y"]
    subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc=s=160x90:r=25:d=24", "-f", "lavfi", "-i", "sine=440:duration=24",
                         "-c:v", "mpeg4", "-g", "25", "-c:a", "aac", f"{folder}/one.mp4"], check=True)
    for name in ("teal", "orange"):
        subprocess.run(ff + ["-f", "lavfi", "-i", f"color=c={name}:s=320x180", "-frames:v", "1", f"{folder}/{name}.png"], check=True)
    subprocess.run(ff + ["-f", "lavfi", "-i", "sine=330:duration=9", f"{folder}/talk.wav"], check=True)


def project(fmt="dvd"):
    over = {"start": 4, "end": 10, "y": 300, "width": 160, "height": 60}
    d = {"version": 1,
         "disc": {"label": "LINKS", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1", "title_key": "menu:main"},
         "titles": [
             {"id": "t1", "name": "Concert", "source": "media/one.mp4", "end_action": "menu:main", "remote_menu": "main",
              "auto_chapter_menu": {"title": "Scenes", "back": "menu:main", "chapters_per_page": 4},
              "chapters": [{"time": 4 * i, "name": n} for i, n in enumerate(("Opening", "Second act", "Third", "Fourth", "Finale"))]},
             {"id": "t2", "name": "Joined", "end_action": "menu:main",
              "clips": [{"source": "media/one.mp4", "out": 8}, {"source": "media/one.mp4", "in": 10, "out": 14}]},
             {"id": "t3", "name": "Pictures", "end_action": "menu:main", "slideshow": {"audio": "media/talk.wav", "slides": [
                 {"image": "media/teal.png", "duration": 3}, {"image": "media/orange.png", "duration": 3}]}},
             {"id": "t4", "name": "Quiz", "source": "media/one.mp4", "in": 2, "out": 22, "end_action": "title:t2",
              "buttons": [{"id": "yes", "x": 100, "action": "title:t1", **over}, {"id": "no", "x": 420, "action": "title:t2", **over}]}],
         "playlists": [{"id": "best", "name": "Best of", "items": ["t1:2", "t2"], "end_action": "menu:main"}],
         "menus": [
             {"id": "main", "buttons": [
                 {"id": "play", "label": "PLAY", "x": 60, "y": 60, "action": "title:t1"},
                 {"id": "chap", "label": "CHAPTERS", "x": 60, "y": 110, "action": "menu:chapters_t1", "highlight": "frame"},
                 {"id": "best", "label": "BEST", "x": 60, "y": 160, "action": "playlist:best"},
                 {"id": "pics", "label": "PICTURES", "x": 60, "y": 210, "action": "title:t3"},
                 {"id": "quiz", "label": "QUIZ", "x": 60, "y": 260, "action": "title:t4"},
                 {"id": "thumb", "label": "JOINED", "x": 400, "y": 180, "size": 20, "action": "title:t2",
                  "thumbnail": {"x": 400, "y": 60, "w": 200, "h": 112}}]},
             {"id": "second", "pages": 2, "buttons": [
                 {"id": "back", "label": "BACK", "x": 60, "y": 380, "action": "menu:main"},
                 {"id": "p2", "label": "PAGE TWO", "x": 60, "y": 100, "page": 2, "action": "title:t4"}]}]}
    if fmt == "bluray":
        d["disc"]["format"] = "bluray"
        d["titles"][3].pop("buttons")
        d["titles"][0]["remote_menu"] = "pop"
        d["menus"].append({"id": "pop", "popup_shows": "buttons", "buttons": [{"id": "again", "label": "AGAIN", "x": 60, "y": 380, "action": "title:t1"}]})
    return d


def pixels(url):
    """A picture the app gives as an address of its own (data:image/png), asked for its colour at a place
    of the 720 x 480 of a DVD: red, green, blue and how much of it is there"""
    data = base64.b64decode(url.split(",", 1)[1])
    w, h = struct.unpack(">II", data[16:24])
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-f", "rawvideo", "-pix_fmt", "rgba", "-"], input=data, capture_output=True, check=True).stdout

    def at(x, y):
        k = (int(y * h / 480) * w + int(x * w / 720)) * 4
        return tuple(raw[k:k + 4])
    return at


class TestSlideAt(unittest.TestCase):
    def test_the_picture_seen_then_until_the_slideshow_is_made(self):
        with tempfile.TemporaryDirectory() as folder:
            p = build_project(project(), os.path.join(folder, FILE), check_files=False)
            t, slide_at = p.title("t3"), oncemore_project.slide_at
            self.assertEqual([os.path.basename(slide_at(t, x).image) for x in (0, 2.9, 3, 99)], ["teal.png", "teal.png", "orange.png", "orange.png"])
            self.assertIsNone(slide_at(p.title("t1"), 0))
            t.source = os.path.join(folder, "made.mkv")
            self.assertIsNotNone(slide_at(t, 0))
            open(t.source, "w").close()
            self.assertIsNone(slide_at(t, 0))

    def test_the_place_of_a_menu_s_page_in_the_chart(self):
        d = project()
        d["flowchart"] = {"positions": {"menu:second~2": [10, 20], "menu:main": [0, 0]}}
        build_project(d, "/x/" + FILE, check_files=False)
        d["flowchart"]["positions"]["menu:second~0"] = [0, 0]
        with self.assertRaises(ProjectError):
            build_project(d, "/x/" + FILE, check_files=False)


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class TestPreviewEngine(unittest.TestCase):
    """What the engine gives for the preview and for a menu's picture"""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="oncemore-links-")
        cls.addClassCleanup(shutil.rmtree, cls.dir, ignore_errors=True)
        media(os.path.join(cls.dir, "media"))
        with open(os.path.join(cls.dir, FILE), "w", encoding="utf-8") as f:
            json.dump(project(), f)
        cls.server = test_gui.GuiServer(cls.dir)
        cls.addClassCleanup(cls.server.close)

    def ask(self, what, d, **more):
        status, r = self.server.call(f"/api/{what}", "POST", {"project": d, **more})
        self.assertEqual(status, 200, r)
        return r

    def near(self, a, b):
        self.assertTrue(all(abs(x - y) < 25 for x, y in zip(a, b)), (a, b))

    def test_a_thumbnail_of_a_slideshow_not_made_yet(self):
        d = project()
        thumb = d["menus"][0]["buttons"][5]
        for change, colour in (({"action": "title:t3"}, (0, 128, 128)), ({"action": "chapter:t3:2"}, (255, 165, 0)),
                               ({"action": "title:t3", "thumbnail": {**thumb["thumbnail"], "time": 4}}, (255, 165, 0))):
            thumb.update(change)
            self.near(pixels(self.ask("sim_menu", d, menu="main")["image"])(500, 116), colour)
        self.assertFalse(os.path.isdir(os.path.join(self.dir, ".oncemore-cache", "slideshow")))

    def test_a_slideshow_not_made_yet_plays_from_picture_to_picture(self):
        d = project()
        d["disc"]["first_play"] = "title:t3"
        r = self.ask("sim", d)
        self.assertEqual((r["title"]["frame"], r["title"]["chapters"]), ({"path": "media/teal.png", "t": 0}, [0, 4]))        # (3 s, and the cross-fade into it; §542)
        r = self.ask("sim", d, state=r["state"], key="next")
        self.assertEqual(r["title"]["frame"]["path"], "media/orange.png")
        # fitted to its sound of 9 s: the chapters are where the disc has them. A sound that is gone stops nothing
        d["titles"][2]["slideshow"]["fit_to_audio"] = True
        self.assertEqual([round(x, 1) for x in self.ask("sim", d)["title"]["chapters"]], [0, 5.5])
        d["titles"][2]["slideshow"]["audio"] = "media/gone.wav"
        self.assertEqual(self.ask("sim", d)["title"]["id"], "t3")

    def test_a_pop_up_menu_is_drawn_over_nothing_too(self):
        d = project("bluray")
        r = self.ask("sim_menu", d, menu="pop")
        at, (x0, y0, x1, y1) = pixels(r["popup"]), r["buttons"][0]["rect"]
        w, h = r["storage"]
        inside = [at(x * 720 / w, y * 480 / h)[3] for x in range(x0, x1, 2) for y in range(y0, y1, 2)]
        self.assertGreater(max(inside), 200)
        self.assertEqual([at(5, 5)[3], at(700, 100)[3]], [0, 0])
        self.assertNotIn("popup", self.ask("sim_menu", d, menu="main"))
        self.assertNotIn("popup", self.ask("sim_menu", project(), menu="main"))


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class Page(unittest.TestCase):
    """The page, with the mouse and the keys"""

    NODE = '#flow g.node[data-node="%s"]'
    MAIN = "S.project.menus.find((m) => m.id === 'main').buttons"
    CM = "S.project.titles[0].auto_chapter_menu"
    # the page at rest: every question it asked is answered, and nothing in it has been made anew since
    WAITS = """(() => { const ask = window.fetch; window.__waits = 0;
      window.fetch = (...a) => { window.__waits += 1; return ask(...a).finally(() => { window.__waits -= 1; }); }; })();"""
    REST = """() => { const w = window.__rest ||= {}; if (!w.obs) { w.t = Date.now(); w.obs = new MutationObserver(() => { w.t = Date.now(); }); w.obs.observe(document.body, { subtree: true, childList: true }); }
      if (window.__waits) w.t = Date.now();
      if (Date.now() - w.t < 350) return false; w.obs.disconnect(); w.obs = null; return true; }"""

    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.mkdtemp(prefix="oncemore-links-")
        cls.addClassCleanup(shutil.rmtree, cls.top, ignore_errors=True)
        media(os.path.join(cls.top, "media"))

    @contextlib.contextmanager
    def app(self, fmt="dvd", edit=None, size=(1400, 900)):
        folder = tempfile.mkdtemp(dir=self.top)
        shutil.copytree(os.path.join(self.top, "media"), os.path.join(folder, "media"))
        d = project(fmt)
        if edit:
            edit(d)
        with open(os.path.join(folder, FILE), "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.server = test_gui.GuiServer(folder)
        try:
            with sync_playwright() as p:
                browser = test_gui.TestGuiBrowser.launch(None, p)
                page = browser.new_page(viewport={"width": size[0], "height": size[1]}, locale="en-US")
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("dialog", lambda q: q.accept())
                page.add_init_script(self.WAITS)
                page.goto(f"{self.server.base}/#token={self.server.app.token}")
                until(page, "typeof S === 'object' && S.project && document.querySelector('#sidebar .active')")
                yield page
                self.assertEqual(errors, [])
                browser.close()
        finally:
            self.server.close()

    def rest(self, page):
        page.wait_for_function(self.REST, timeout=60000)

    def valid(self, page):
        status, r = self.server.call("/api/validate", "POST", {"project": page.evaluate("S.project")})
        self.assertTrue(status == 200 and r["valid"], r)

    def is_(self, page, js, value):
        """waited for: what the page has under `js`"""
        until(page, f"JSON.stringify({js}) === {json.dumps(json.dumps(value, separators=(',', ':'), ensure_ascii=False))}")

    def says(self, page, words):
        until(page, f"document.querySelector('#statusbar').innerText.includes({words})")

    def mid(self, page, sel, fx=0.5, fy=0.5):
        b = page.locator(sel).first.bounding_box()
        return b["x"] + b["width"] * fx, b["y"] + b["height"] * fy

    def pull(self, page, a, b, key=None):
        """dragged with the mouse from a to b (selectors, or places), and what is lit as it is let go"""
        (x, y), (u, v) = (p if isinstance(p, tuple) else self.mid(page, p) for p in (a, b))
        page.mouse.move(x, y)
        if key:
            page.keyboard.down(key)
        page.mouse.down()
        page.mouse.move(x + 5, y + 5)
        page.mouse.move(x + 10, y + 10)
        page.mouse.move(u, v, steps=6)
        lit = page.evaluate("document.querySelector('.whip-target')?.dataset.node ?? null")
        page.mouse.up()
        if key:
            page.keyboard.up(key)
        return lit

    def open(self, page, kind, id):
        page.locator(f'#sidebar [data-view="{kind}"][data-id="{id}"]').dblclick()
        until(page, f"S.sel.view === '{kind}' && S.sel.id === '{id}'")
        self.rest(page)

    def chart(self, page, pages=False):
        page.evaluate("() => select('flow')")
        page.locator("#flow g.node").first.wait_for()
        self.rest(page)
        if pages:
            page.click("#flow-pages")
            page.locator(self.NODE % "menu:second~2").wait_for()
            self.rest(page)

    def into_view(self, page, *nodes):
        """boxes of the flowchart, scrolled to where the mouse reaches them"""
        for n in nodes:
            page.evaluate("(q) => document.querySelector(q).scrollIntoView({ block: 'nearest', inline: 'nearest' })", self.NODE % n)

    def popup(self, page, sel, **at):
        """the rows of the menu a right-click opens there, by their words"""
        x, y = self.mid(page, sel, **at) if isinstance(sel, str) else sel
        page.mouse.click(x, y, button="right")
        page.locator(".popup button:enabled").first.wait_for()
        return page.evaluate("[...document.querySelectorAll('.popup button:enabled')].map((b) => b.innerText.split('\\n')[0].trim())")

    def choose(self, page, words):
        """a row of the menu that is open"""
        page.locator(".popup button:enabled").filter(has_text=page.evaluate(words)).first.click()


class TestLinks(Page):
    # ---- what is over a video ----

    def test_delete_takes_the_button_that_was_pressed_not_its_title(self):
        titles, over = "S.project.titles.map((x) => x.id)", "(S.project.titles.find((x) => x.id === 't4')?.buttons || []).map((b) => b.id)"
        lit = "[document.querySelectorAll('.tbtn-box.on').length, document.querySelectorAll('.tbtn-row.on').length]"
        with self.app() as page:
            self.open(page, "title", "t4")
            r = page.locator(".tl-ruler").bounding_box()
            page.mouse.click(r["x"] + r["width"] * 6 / 24, r["y"] + r["height"] / 2)
            page.locator("[data-tbox]").first.wait_for()
            page.keyboard.press("Delete")           # (the timeline was pressed last)
            self.says(page, "t('why_delete_key')")
            self.assertEqual(page.evaluate(titles), ["t1", "t2", "t3", "t4"])
            page.mouse.click(*self.mid(page, '[data-tbox="0"]'))
            self.is_(page, lit, [1, 1])
            page.keyboard.press("Delete")
            self.is_(page, over, ["no"])
            self.assertEqual(page.evaluate(titles), ["t1", "t2", "t3", "t4"])
            page.keyboard.press("Delete")           # (none is chosen now)
            self.assertEqual(page.evaluate(over), ["no"])
            # the empty picture pressed: chosen no more
            page.mouse.click(*self.mid(page, '[data-tbox="0"]'))
            self.is_(page, lit, [1, 1])
            page.mouse.click(*self.mid(page, ".monitor-screen", fy=0.1))
            self.is_(page, lit, [0, 0])
            # its row, and its right-click menu
            page.locator('#inspector [data-tbtn="0"] input[data-k="id"]').click()
            self.is_(page, lit, [1, 1])
            self.popup(page, '[data-tbox="0"]')
            self.choose(page, "t('delete')")
            self.is_(page, over, [])
            self.valid(page)

    # ---- the Assistant ----

    def test_the_assistant_turns_to_a_page_nothing_opens(self):
        def edit(d):
            d["menus"][1]["buttons"][0]["page"] = 1
        with self.app(edit=edit) as page:
            asked = "S.nav?.of === JSON.stringify(S.project)"
            until(page, asked)
            problem = page.locator("#as-panel .as-problems li").filter(has_text="second")

            def panel():
                until(page, asked)
                if not page.locator("#as-panel").count():
                    page.locator('#assistant [data-as="more"]').last.click()
                page.locator("#as-panel").wait_for()
                self.rest(page)
            panel()
            problem.first.locator("[data-fix$=':button']").click()
            until(page, f"{self.MAIN}.some((b) => b.action === 'menu:second')")
            self.valid(page)
            panel()
            # the page that is left: turned to, not taken off the disc
            self.assertIn(page.evaluate("t('as_lost_page', { m: 'second', n: 2 })"), problem.first.inner_text())
            self.assertEqual(problem.first.locator("[data-fix$=':drop']").count(), 0)
            problem.first.locator("[data-fix$=':turn']").click()
            self.is_(page, "S.project.menus[1].buttons.filter((b) => b.action === 'page:next').map((b) => b.page)", [1])
            self.valid(page)
            panel()
            self.assertEqual(problem.count(), 0)

    # ---- the flowchart ----

    def test_a_page_of_a_menu_in_the_chart(self):
        with self.app(size=(1500, 2000)) as page:
            self.chart(page, pages=True)
            second = self.NODE % "menu:second~2"
            self.into_view(page, "menu:second~2", "menu:main")
            self.assertEqual(self.pull(page, self.NODE % "menu:main" + ' [data-btn="0"]', second + " > rect"), "menu:second~2")
            self.is_(page, self.MAIN + "[0].action", "menu:second:p2")
            self.valid(page)
            self.rest(page)
            # the disc's start cannot open a page of its own: not lit, and why
            self.into_view(page, "menu:second~2", "fp")
            self.assertIsNone(self.pull(page, self.NODE % "fp" + " circle", second + " > rect"))
            self.says(page, "t('flow_first_page')")
            self.assertEqual(page.evaluate("S.project.disc.first_play"), "title:t1")
            # a title of the Project panel: a button on that page
            self.into_view(page, "menu:second~2")
            page.drag_and_drop('#sidebar [data-view="title"][data-id="t3"]', second)
            self.is_(page, "S.project.menus[1].buttons.slice(2).map((b) => [b.action, b.page])", [["title:t3", 2]])
            self.valid(page)
            self.rest(page)
            # moved by hand: the project holds its place, and the chart stays where it was scrolled to
            page.set_viewport_size({"width": 1500, "height": 800})
            self.rest(page)
            page.evaluate("() => { const m = document.querySelector('#main'); m.scrollTop = 90; document.querySelector('#flow svg').dataset.old = 1; }")
            self.into_view(page, "menu:second~2")
            at, down = self.mid(page, second + " > rect"), page.evaluate("document.querySelector('#main').scrollTop")
            self.assertGreater(down, 20)
            self.pull(page, at, (at[0] - 40, at[1]), key="Alt")      # (sideways: the chart stays as high)
            until(page, "Array.isArray(S.project.flowchart?.positions?.['menu:second~2'])")
            until(page, "document.querySelector('#flow g.node') && !document.querySelector('#flow svg').dataset.old")
            self.assertEqual(page.evaluate("document.querySelector('#main').scrollTop"), down)
            self.valid(page)
            page.keyboard.press(f"{mod(page)}+z")
            until(page, "!S.project.flowchart?.positions?.['menu:second~2']")

    def test_a_menu_is_one_box_with_all_its_buttons_and_every_title_has_a_picture(self):
        def edit(d):
            d["menus"][0]["buttons"] += [{"id": f"b{i}", "label": f"NUMBER {i}", "x": 640, "y": 20 + 40 * i, "size": 16, "action": "title:t1"} for i in range(6)]
        with self.app(edit=edit) as page:
            self.chart(page)
            self.assertEqual(page.locator(self.NODE % "menu:second~2").count(), 0)
            self.assertIn(page.evaluate("t('flow_n_pages', { n: 2 })"), page.locator(self.NODE % "menu:second").text_content())
            rows = page.locator(self.NODE % "menu:main" + " [data-btn]")
            self.assertEqual(rows.count(), 7)
            more = page.locator(self.NODE % "menu:main" + " [data-more]")
            self.assertIn(page.evaluate("t('flow_rest', { n: 5 })"), more.text_content())
            more.click()
            until(page, f"document.querySelectorAll('{self.NODE % 'menu:main'} [data-btn]').length === 12")
            # no box over another: every row is there for the mouse
            self.assertEqual(page.evaluate("""() => { const l = [...document.querySelectorAll('#flow g.node')].map((g) => { const b = g.getBoundingClientRect(); return [g.dataset.node, b.left, b.top, b.right, b.bottom]; });
              return l.flatMap((a, i) => l.slice(i + 1).filter((b) => a[1] < b[3] && b[1] < a[3] && a[2] < b[4] && b[2] < a[4]).map((b) => [a[0], b[0]])); }"""), [])
            for t, name in (("t1", "one.mp4"), ("t2", "one.mp4"), ("t3", "teal.png"), ("t4", "one.mp4")):
                self.assertIn(name, page.locator(self.NODE % f"title:{t}" + " image").get_attribute("href"))

    def test_the_chart_goes_on_where_it_is_held_at_its_edge(self):
        with self.app(size=(1300, 760)) as page:
            self.chart(page)
            x, y = self.mid(page, self.NODE % "menu:main" + ' [data-btn="0"]')
            f = page.locator("#main").bounding_box()
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + 10, y + 10)
            page.mouse.move(x + 60, f["y"] + f["height"] - 8, steps=6)
            there = f"((r) => r.bottom < {f['y'] + f['height'] - 40})(document.querySelector('{self.NODE % 'playlist:best'} > rect').getBoundingClientRect())"
            self.assertFalse(page.evaluate(there))
            until(page, there)
            page.mouse.move(*self.mid(page, self.NODE % "playlist:best" + " > rect"), steps=4)
            page.mouse.up()
            self.is_(page, self.MAIN + "[0].action", "playlist:best")

    def test_the_question_which_button_stays_until_it_is_answered(self):
        with self.app(size=(1500, 2000)) as page:
            self.chart(page)
            self.pull(page, self.mid(page, self.NODE % "menu:main" + " > rect", fy=0.15), self.NODE % "title:t2" + " > rect")
            page.locator(".popup button:enabled").first.wait_for()
            self.choose(page, "'CHAPTERS'")
            self.is_(page, self.MAIN + "[1].action", "title:t2")
            # the automatic chapter menu's buttons follow the chapters: its BACK is offered
            self.rest(page)
            self.pull(page, self.mid(page, self.NODE % "menu:chapters_t1" + " > rect", fy=0.3), self.NODE % "title:t4" + " > rect")
            self.assertIn(page.evaluate("t('flow_auto_menu')"), page.locator(".popup").inner_text())
            page.locator(".popup button:enabled").first.click()
            self.is_(page, self.CM + ".back", "title:t4")
            # the ◎ beside “Link to”: not to the menu the button is on, and why
            page.evaluate("() => { select('menu', 'main'); S.element = { kind: 'button', i: 0 }; S.sels = [S.element]; renderAll(); }")
            self.rest(page)
            self.pull(page, '#inspector [data-whip="action"]', '#sidebar .nav-item[data-view="menu"][data-id="main"]')
            self.says(page, "t('flow_own_menu')")
            self.assertEqual(page.evaluate(self.MAIN + "[0].action"), "title:t1")
            self.pull(page, '#inspector [data-whip="action"]', '#sidebar .nav-item[data-view="menu"][data-id="second"]')
            self.is_(page, self.MAIN + "[0].action", "menu:second")
            self.valid(page)

    def test_right_clicks_in_the_chart(self):
        with self.app() as page:
            self.chart(page)
            for node in ("fp", "title_key", "menu:main", "menu:chapters_t1", "title:t1", "playlist:best"):
                self.into_view(page, node)
                self.assertTrue(self.popup(page, f"{self.NODE % node} > {'circle' if node == 'fp' else 'rect'}", fy=0.3), node)
                page.keyboard.press("Escape")
                until(page, "!document.querySelector('.popup')")
            # a button's link, and what a box of the player's own says when it is pressed
            self.into_view(page, "menu:main")
            self.popup(page, self.NODE % "menu:main" + ' [data-btn="2"]')
            self.choose(page, "t('flow_cut')")
            self.is_(page, f"[{self.MAIN}[2].action, {self.MAIN}[2].label]", ["stop", "BEST"])
            page.locator(self.NODE % "stop").wait_for()
            self.rest(page)
            self.into_view(page, "stop")
            page.mouse.click(*self.mid(page, self.NODE % "stop" + " > rect"))
            self.says(page, "t('flow_box_stop')")
            # a line: where it shows, alone
            line = """(q) => { for (const x of document.querySelectorAll('#flow path.edge-hit')) { const l = x.items?.() || [], n = x.getTotalLength();
                if (l.length !== 1 || !l[0].label.startsWith(q)) continue;
                for (let f = 1; f < 40; f++) { const p = x.getPointAtLength(n * f / 40).matrixTransform(x.getScreenCTM()), all = document.elementsFromPoint(p.x, p.y); if (all[0] === x && all.filter((y) => y.items).length === 1) return [p.x, p.y]; } }
              return null; }"""
            self.into_view(page, "title:t4", "title:t2")
            at = page.evaluate(line, "Quiz →")
            self.assertTrue(at)
            self.popup(page, tuple(at))
            self.choose(page, "t('flow_auto')")
            self.is_(page, "S.project.titles.find((x) => x.id === 't4').end_action ?? null", None)
            self.rest(page)
            # the chart itself
            free = page.evaluate("""() => { const r = document.querySelector('#main').getBoundingClientRect();
              for (let y = r.bottom - 20; y > r.top; y -= 15) for (let x = r.left + 20; x < r.right - 20; x += 15) if (document.elementFromPoint(x, y)?.matches('#flow, svg.flow-svg')) return [x, y]; }""")
            self.popup(page, tuple(free))
            self.choose(page, "t('flow_pages')")
            page.locator(self.NODE % "menu:second~2").wait_for()
            self.valid(page)

    # ---- playlists ----

    def test_a_playlist_takes_what_is_dropped_on_it(self):
        items, pics = "S.project.playlists[0].items", '#sidebar [data-view="title"][data-id="t3"]'
        with self.app() as page:
            self.open(page, "playlist", "best")
            page.drag_and_drop(pics, '#main [data-item="0"]')
            self.is_(page, items, ["t3", "t1:2", "t2"])
            page.drag_and_drop(pics, "#add-item")
            self.is_(page, items, ["t3", "t1:2", "t2", "t3"])
            page.drag_and_drop(pics, '#sidebar [data-view="playlist"][data-id="best"]')
            self.is_(page, items, ["t3", "t1:2", "t2", "t3", "t3"])
            page.drag_and_drop('#sidebar [data-view="menu"][data-id="main"]', '#main [data-item="0"]')
            self.says(page, "t('pl_takes')")
            self.assertEqual(page.evaluate(items + ".length"), 5)
            self.popup(page, '#main [data-item="1"] .n')
            self.choose(page, "t('move_up')")
            self.is_(page, items + ".slice(0, 2)", ["t1:2", "t3"])
            self.popup(page, '#main [data-item="1"] .n')
            self.choose(page, "t('delete')")
            self.is_(page, items, ["t1:2", "t2", "t3", "t3"])
            self.valid(page)
            # on its box in the flowchart it is what follows, and that is said
            self.chart(page)
            self.into_view(page, "playlist:best")
            page.drag_and_drop(pics, self.NODE % "playlist:best")
            self.is_(page, "S.project.playlists[0].end_action", "title:t3")
            self.says(page, "t('flow_after_list', { p: 'Best of', a: actionLabel('title:t3') })")
            self.assertEqual(page.evaluate(items + ".length"), 4)

    # ---- the preview ----

    def preview(self, page):
        page.evaluate("() => select('sim')")
        disc_in(page)

    def to_menu(self, page):
        page.keyboard.press("m")
        until(page, "S.sim?.state?.domain === 'menu' && document.querySelector('#sim-screen .hit')")

    def press(self, page, id):
        """a button of the menu on the screen, by its number on the remote"""
        page.keyboard.press(str(page.evaluate(f"{self.MAIN}.findIndex((b) => b.id === '{id}') + 1")))
        until(page, "S.sim.state.domain === 'title'")

    def test_the_keys_are_the_remote_s_and_the_time_goes_with_the_video(self):
        with self.app() as page:
            self.preview(page)
            self.to_menu(page)
            for press in (lambda: page.click('[data-key="down"]'), lambda: page.keyboard.press("ArrowDown"),
                          lambda: (page.mouse.click(*self.mid(page, "#sim-status", fx=0.95, fy=0.9)), page.keyboard.press("ArrowUp"))):
                was = page.evaluate("S.sim.state.button")
                press()
                until(page, f"S.sel.view === 'sim' && S.sim?.state.button !== {was}")
            # a title with a start and an end of its own: from the one to the other, in the disc's times
            self.press(page, "quiz")
            now = "[document.querySelector('#sim-screen video')?.currentTime, Number(document.querySelector('#sim-seek')?.value), Number(document.querySelector('#sim-seek')?.max)]"
            until(page, f"(([v, at, all]) => v > 2.6 && at > 0.5 && Math.abs(v - 2 - at) < 0.4 && all === 20)({now})")
            self.assertNotEqual(page.evaluate("document.querySelector('#sim-seek').nextElementSibling.textContent"), "00:00:00.000")
            page.mouse.click(*self.mid(page, "#sim-seek", fx=0.4))
            until(page, f"S.sim.state.time > 6 && (([v, at]) => v > 9 && Math.abs(v - 2 - at) < 0.4)({now})")
            self.to_menu(page)                      # (the slider pressed took the keys from the remote)

    def test_a_slideshow_that_is_not_made_yet(self):
        with self.app() as page:
            self.open(page, "menu", "main")
            page.click('#stage .el[data-kind="button"][data-i="5"]')
            page.select_option('#inspector select[data-k="action"]', "title:t3")
            self.is_(page, self.MAIN + "[5].action", "title:t3")
            until(page, "decodeURIComponent(document.querySelector('.stage .thumb-pv img')?.src || '').includes('teal.png')")
            page.click('[data-sp="normal"]')
            until(page, "!S.previewBusy && (S.preview || !document.querySelector('#modal').hidden)")
            self.assertTrue(page.evaluate("document.querySelector('#modal').hidden"))
            self.preview(page)
            self.to_menu(page)
            self.press(page, "pics")
            until(page, "decodeURIComponent(document.querySelector('#sim-screen img.base')?.src || '').includes('teal.png') || document.querySelector('#sim-screen video')")
            until(page, "document.querySelector('#sim-screen video')?.currentTime > 0.3")
            self.assertEqual(page.evaluate("document.querySelectorAll('#sim-screen .sim-msg').length"), 0)

    def test_a_pop_up_menu_over_the_film(self):
        with self.app("bluray") as page:
            self.preview(page)
            until(page, "document.querySelector('#sim-screen video')?.currentTime > 0.5")
            self.to_menu(page)
            until(page, "document.querySelector('#sim-screen svg.pop image') && document.querySelector('#sim-screen img.base.film')?.naturalWidth > 0")
            self.assertIn("one.mp4", page.evaluate("decodeURIComponent(document.querySelector('#sim-screen img.base.film').src)"))
            self.assertIn(page.evaluate("t('sim_pop')"), page.locator("#sim-status").inner_text())
            # begun with, it is a menu like any other: there is no film behind it
            page.evaluate("() => { S.simFrom = 'pop'; simRestart(); }")
            until(page, "S.sim?.state?.menu === 'pop' && !S.simPop && document.querySelector('#sim-screen .hit') && !document.querySelector('svg.pop')")

    # ---- for all, and for one ----

    def test_a_chapter_without_a_name_and_the_colour_of_a_chapter_menu_s_words(self):
        with self.app() as page:
            page.evaluate("() => select('menu', 'chapters_t1')")
            page.locator(".ch-spot").nth(1).click()
            page.fill("#ch-edit-text", "")
            self.assertEqual(page.get_attribute("#ch-edit-text", "placeholder"), "Chapter 2")
            self.assertIn("Chapter 2", page.inner_text("#ch-edit-none"))
            page.click("#ch-edit-labels")
            until(page, "document.activeElement.id === 'cm-labels'")
            self.is_(page, "chapterEntries(S.project.titles[0]).map((c) => c.name || '')", ["Opening", "", "Third", "Fourth", "Finale"])
            page.evaluate("() => select('menu', 'chapters_t1')")
            page.click('#cm-scope [value="page"]')
            page.locator("#cm-ink").fill("#203040")
            self.is_(page, self.CM + ".pages", [{"text_color": "#203040"}])
            page.click("#cm-ink-same")
            self.is_(page, f"({self.CM}.pages || []).filter((x) => x?.text_color)", [])
            page.click('#cm-scope [value="all"]')
            page.locator("#cm-ink").fill("#ff8800")
            self.is_(page, self.CM + ".text_color", "#FF8800")
            self.valid(page)

    def test_a_colour_picked_after_its_box_was_ticked_is_whole(self):
        with self.app() as page:
            self.open(page, "menu", "main")
            page.click('[data-cs-on="normal_color"]')
            self.is_(page, "S.project.menus[0].normal_color", "#FFFFFF66")
            page.locator('[data-cs="normal_color"]').fill("#ffff00")
            self.is_(page, "S.project.menus[0].normal_color", "#FFFF00")
            # (how much of it is seen, set by hand: kept)
            page.locator('[data-cs-a="normal_color"]').fill("40")
            self.is_(page, "S.project.menus[0].normal_color", "#FFFF0066")
            page.locator('[data-cs="normal_color"]').fill("#00ff00")
            self.is_(page, "S.project.menus[0].normal_color", "#00FF0066")

    def test_what_one_button_has_is_set_for_several(self):
        three = f"{self.MAIN}.slice(0, 3)"
        with self.app() as page:
            self.open(page, "menu", "main")
            page.click('#stage .el[data-kind="button"][data-i="0"]')
            for i in (1, 2):
                page.click(f'#stage .el[data-kind="button"][data-i="{i}"]', modifiers=["Shift"])
            until(page, "S.sels.length === 3 && document.querySelector('#several')")
            for k in ("bold", "underline", "outline", "auto_activate"):
                page.click(f'#several [data-ms="{k}"]')
                until(page, f"{three}.every((b) => b.{k}) && !{self.MAIN}[3].{k}")
            page.fill("#ms-tracking", "4")
            page.keyboard.press("Tab")
            self.is_(page, f"{three}.map((b) => b.letter_spacing)", [4, 4, 4])
            page.select_option("#ms-highlight", "frame")
            self.is_(page, f"{three}.map((b) => b.highlight)", ["frame", "frame", "frame"])
            self.valid(page)
            # one of them alone put back: for the three the box is half ticked
            page.evaluate("() => commit((p) => { delete p.menus[0].buttons[1].bold; })")
            until(page, """document.querySelector('#several [data-ms="bold"]').indeterminate""")
            page.click('#several [data-ms="bold"]')
            until(page, f"{three}.every((b) => b.bold)")

    def test_no_link_is_left_to_what_is_gone(self):
        def edit(d):
            d["titles"][3]["buttons"][0]["action"] = "chapter:t1:3"
            d["disc"]["layer_break"] = "t1:3"
            d["playlists"][0]["items"] = ["t2"]
        with self.app(edit=edit) as page:
            self.valid(page)
            self.open(page, "title", "t1")
            page.evaluate("() => runCommand('clear_chapters')")
            until(page, "S.project.titles[0].chapters.length === 1")
            self.assertEqual(page.evaluate("[S.project.titles[3].buttons[0].action.split(':')[1], S.project.disc.layer_break ?? null]"), ["t1", None])
            self.valid(page)
            # a title a playlist was all of: the playlist goes too, and so does what plays it
            self.open(page, "title", "t2")
            page.evaluate("() => runCommand('delete')")
            until(page, "S.project.titles.length === 3")
            self.assertEqual(page.evaluate(f"[(S.project.playlists || []).length, {self.MAIN}[2].action]"), [0, "stop"])
            self.valid(page)


if __name__ == "__main__":
    unittest.main()
