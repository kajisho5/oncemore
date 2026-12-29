"""How somebody begins (DECISIONS §510): the start screen, templates, Quick
disc, Save as, bringing files in, and the Project panel.

Each of these was seen going wrong with a real mouse: a video dropped on the
place for it went elsewhere, Blu-ray became a DVD, a copy went to the top of
the disk, taking a file out made Undo take a title.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from tests import test_gui
from tests.pagekeys import mod
from tests import test_assistant
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

# files let go over a point, each event going to what lies there at that moment
DROP = """([x, y, files]) => { const dt = new DataTransfer();
  for (const [name, b64] of files) dt.items.add(new File([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], name, { lastModified: 1 }));
  for (const type of ["dragenter", "dragover", "drop"])
    document.elementFromPoint(x, y).dispatchEvent(new DragEvent(type, { dataTransfer: dt, bubbles: true, cancelable: true, clientX: x, clientY: y })); }"""

# how well the letters of an element are read on its ground (WCAG's ratio)
CONTRAST = """(el) => { const rgb = (c) => c.match(/[\\d.]+/g).map(Number), lum = (c) => c.slice(0, 3).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; })
    .reduce((n, v, i) => n + v * [0.2126, 0.7152, 0.0722][i], 0);
  let ground = null; for (let e = el; e && !ground; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > 0.5) ground = c; }
  const [a, b] = [lum(rgb(getComputedStyle(el).color)), lum(ground)].sort((x, y) => y - x); return (a + 0.05) / (b + 0.05); }"""

JA = re.compile("[ぁ-んァ-ヶ一-龠]")


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestEarlyStart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = tempfile.mkdtemp(prefix="oncemore-start-files-")
        cls.addClassCleanup(shutil.rmtree, cls.files, ignore_errors=True)
        ff = ["ffmpeg", "-v", "error", "-y"]
        for name, tone in (("film.mp4", 440), ("two.mp4", 660)):
            subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc=s=160x90:r=25:d=3", "-f", "lavfi", "-i", f"sine={tone}:duration=3",
                                 "-c:v", "mpeg4", "-c:a", "aac", cls.file(name)], check=True)
        subprocess.run(ff + ["-f", "lavfi", "-i", "sine=330:duration=7", cls.file("tune.wav")], check=True)
        subprocess.run(ff + ["-f", "lavfi", "-i", "color=c=teal:s=320x180", "-frames:v", "1", cls.file("photo.png")], check=True)
        for name, data in (("words.srt", "1\n00:00:01,000 --> 00:00:02,000\nHello\n"), ("cut.mp4", ""), ("写真.heic", "x"), ("台本.pdf", "x"), ("noending", "x")):
            with open(cls.file(name), "w", encoding="utf-8") as f:
                f.write(data)

    @classmethod
    def file(cls, name):
        return os.path.join(cls.files, name)

    def app(self, project=None, media=(), name="発表会"):
        """The app on a folder: with this project and these files in it, else with nothing."""
        self.top = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-start-"))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.dir = self.folder(name, project, media)
        self.s = test_gui.GuiServer(self.dir)
        self.addCleanup(self.s.close)
        return self.s

    def folder(self, name, project=None, media=()):
        folder = os.path.join(self.top, name)
        os.makedirs(os.path.join(folder, "media") if project is not None else folder)
        for f in media:
            shutil.copy(self.file(f), os.path.join(folder, "media", f))
        if project is not None:
            disc = {"label": name, "standard": "NTSC", "aspect": "16:9", **project.get("disc", {})}
            with open(os.path.join(folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
                json.dump({"version": 1, "titles": [], **project, "disc": disc}, f)
        return folder

    def page(self, p, lang="en-US", size=(1400, 900)):
        browser = test_gui.TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": size[0], "height": size[1]}, locale=lang)
        self.said, self.errors = [], []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("dialog", lambda d: (self.said.append(d.message), d.accept()))
        self.load(page)
        return page

    def load(self, page):
        page.goto("about:blank")
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        until(page, "typeof S !== 'undefined' && S.dir && (S.project || document.querySelector('#np-template')?.options.length)")

    def when(self, page, true):
        for _ in range(1200):
            if true():
                return
            page.wait_for_timeout(50)
        self.fail("it did not come")

    def drop(self, page, where, *files):
        """Files let go over `where`, as they come from the Finder: a cover that comes up on the way takes the
        drop then (a test that sends it to the box itself does not see that)."""
        r = page.locator(where).first.bounding_box()
        x, y = r["x"] + r["width"] / 2, r["y"] + r["height"] / 2
        paths = [f if os.path.isabs(f) else self.file(f) for f in files]
        if page.context.browser.browser_type.name == "chromium":            # (the browser's own drag)
            cdp = page.context.new_cdp_session(page)
            data = {"items": [], "files": paths, "dragOperationsMask": 1}
            for kind in ("dragEnter", "dragOver", "drop"):
                cdp.send("Input.dispatchDragEvent", {"type": kind, "x": x, "y": y, "data": data})
            return
        sent = []
        for path in paths:
            with open(path, "rb") as f:
                sent.append([os.path.basename(path), base64.b64encode(f.read()).decode()])
        page.evaluate(DROP, [x, y, sent])

    def row(self, page, name):
        return page.locator(f".media-item[data-media='media/{name}']")

    def done(self, page):
        self.assertEqual(self.errors, [])
        page.context.browser.close()

    # ------------------------------------------------------------ the start screen
    def test_what_the_start_screen_shows_is_what_is_made(self):
        s = self.app({"disc": {"label": "LAST YEAR"}})
        own = s.call("/api/save_project_template", "POST", {"name": "Ours"})[1]["id"]
        presets = s.call("/api/project_templates")[1]["presets"]
        s.call("/api/switch", "POST", {"path": self.folder("next"), "create": True})
        with sync_playwright() as p:
            page = self.page(p)
            shown = lambda: page.eval_on_selector_all("#np-template option", "(l) => l.map((o) => o.value)")
            chosen = lambda: page.evaluate("[document.querySelector('input[name=np-mode]:checked').value, document.querySelector('#np-std').value, document.querySelector('#np-aspect').value]")
            of = lambda f: ["preset:" + x["id"] for x in presets if x["format"] == f]
            self.assertTrue(of("dvd") and of("bluray"))
            self.assertEqual(shown(), of("dvd") + [own])
            page.check("input[name=np-mode][value=bluray]")
            self.assertEqual(shown(), of("bluray") + [own])
            # one of one's own shows what it was made with; what is changed then is what is made
            page.select_option("#np-template", own)
            self.assertEqual(chosen(), ["dvd", "NTSC", "16:9"])
            page.check("input[name=np-mode][value=bluray]")
            page.select_option("#np-std", "PAL")
            page.select_option("#np-aspect", "4:3")
            page.fill("#np-label", "THIS YEAR")
            page.click("#np-from-template")
            until(page, "S.project")
            disc = page.evaluate("S.project.disc")
            self.assertEqual([disc[k] for k in ("label", "format", "standard", "aspect")], ["THIS YEAR", "bluray", "PAL", "4:3"])
            # (a new Blu-ray, so in 2.0 it uses the whole disc as every new one does: §501)
            self.assertEqual(disc.get("bluray"), {"fit": "disc"} if page.evaluate("is2()") else None)
            # and a built-in one with Blu-ray ticked is no DVD
            s.call("/api/switch", "POST", {"path": self.folder("third"), "create": True})
            self.load(page)
            page.check("input[name=np-mode][value=bluray]")
            page.click("#np-from-template")
            until(page, "S.project")
            self.assertEqual(page.evaluate("S.project.disc.format"), "bluray")
            self.done(page)

    def test_another_project_from_the_start_screen_and_back(self):
        s = self.app({"disc": {"label": "OURS"}}, name="ours")
        there = self.folder("sports day", {"disc": {"label": "SPORTS"}})
        for d in (there, self.dir):
            s.call("/api/switch", "POST", {"path": d})
        with sync_playwright() as p:
            page = self.page(p)
            def new(name):
                page.evaluate("() => { window.oncemoreCommand('new_project'); }")
                page.fill("#fb-name", name)
                page.click("#fb-ok")
            # a name that is taken is said: the project there is not opened as if it were the new one
            new("sports day")
            page.locator("#fb-taken").wait_for()
            self.assertIn("sports day", page.inner_text("#fb-err"))
            self.assertEqual(page.evaluate("[S.dir, S.project.disc.label]"), [self.dir, "OURS"])
            page.fill("#fb-name", "next year")
            page.click("#fb-ok")
            page.locator("#np-back").wait_for()
            # the menu bar is in reach, and Escape goes back only when nothing else is open
            page.locator("#menubar > button").first.click()
            page.locator(".popup button").first.wait_for()
            page.keyboard.press("Escape")
            page.locator(".popup").wait_for(state="hidden")
            self.assertTrue(page.locator("#np-back").is_visible())
            page.click("#np-open-other")
            page.locator("#fb-list .fb-item").first.wait_for()
            page.keyboard.press("Escape")
            page.locator("#modal").wait_for(state="hidden")
            self.assertTrue(page.locator("#np-back").is_visible())
            page.keyboard.press("Escape")
            until(page, "S.project?.disc.label === 'OURS'")
            # by the button too, or to one of the last ones
            new("next year")
            page.click("#np-back")
            until(page, "S.project?.disc.label === 'OURS'")
            new("next year")
            page.locator("[data-np-recent]", has_text="sports day").click()
            until(page, "S.project?.disc.label === 'SPORTS'")
            # and while a project is made, it is said and nothing can be pressed twice
            new("a third")
            page.locator("#np-empty").wait_for()
            held = []
            page.route("**/api/new", lambda r: held.append(r))
            page.click("#np-empty")
            until(page, "document.querySelector('#np-said').textContent")
            self.assertEqual(page.locator(".np-dialog button:enabled").count(), 0)
            self.when(page, lambda: held)
            held[0].continue_()
            until(page, "S.project?.disc.label === 'MY_DISC'")
            self.done(page)

    def test_quick_disc_begins_with_what_was_chosen(self):
        self.app()
        with sync_playwright() as p:
            page, asked = self.page(p), []
            page.route("**/api/build", lambda r: (asked.append(1), r.fulfill(status=422, content_type="application/json", body='{"error": "not in this test"}')))
            page.fill("#np-label", "母の発表会 2026")
            page.check("input[name=np-mode][value=bluray]")
            page.select_option("#np-std", "PAL")
            # a picture or a folder here: what to do with it is said
            self.drop(page, "#np-label", "photo.png", "noending")
            until(page, "document.querySelector('#np-said').textContent")
            self.assertRegex(page.inner_text("#np-said"), r"project first.*Quick disc.*folder")
            self.drop(page, "#np-label", "film.mp4")
            page.locator("#qd-go:enabled").wait_for()
            self.assertEqual(page.evaluate("[document.querySelector('input[name=qd-mode]:checked').value, ...['#qd-std', '#qd-aspect', '#qd-label'].map((x) => document.querySelector(x).value)]"),
                             ["bluray", "PAL", "16:9", "母の発表会 2026"])
            # what is dropped is added, beside the box too; what is no video is named, and the others stay
            files = lambda: page.locator("#qd-files .qd-file span").all_inner_texts()
            self.drop(page, "#qd-drop", "photo.png", "cut.mp4")
            until(page, "document.querySelectorAll('#qd-files .qd-file').length === 2")
            self.assertEqual(files(), ["film.mp4", "cut.mp4"])
            self.assertIn("photo.png", page.inner_text("#qd-left"))
            self.drop(page, "#qd-label", "two.mp4", "film.mp4")
            until(page, "document.querySelectorAll('#qd-files .qd-file').length === 3")
            self.assertEqual(files(), ["film.mp4", "cut.mp4", "two.mp4"])
            self.assertTrue(page.is_disabled("#qd-go"))
            self.assertIn("skip", page.get_attribute("#qd-go", "title"))
            page.click("[data-qd-duplicate] + button")
            self.assertEqual(files(), ["film.mp4", "cut.mp4", "two.mp4"])
            # a file that cannot be read stops it before anything is made of it, by its name
            page.click("#qd-go")
            page.locator("#qd-error").wait_for(timeout=120000)
            self.assertIn("cut.mp4", page.inner_text("#qd-error"))
            self.assertEqual((page.evaluate("S.project.titles"), asked), ([], []))
            # without it, the disc is made and has the name
            self.s.call("/api/switch", "POST", {"path": self.folder("again"), "create": True})
            self.load(page)
            page.fill("#np-label", "母の発表会 2026")
            page.click("#np-quick")
            self.drop(page, "#qd-drop", "film.mp4", "cut.mp4")
            page.click("[data-qd-out='1']")
            self.assertEqual(files(), ["film.mp4"])
            page.click("#qd-go")
            self.when(page, lambda: asked)
            made = page.evaluate("S.project")
            self.assertEqual(made["disc"]["label"], "母の発表会 2026")
            self.assertIn("母の発表会 2026", [x["text"] for x in made["menus"][0]["texts"]])
            self.done(page)

    def test_ok_before_the_folders_have_come(self):
        self.app({"disc": {"label": "OURS"}}, name="ours")
        with sync_playwright() as p:
            page = self.page(p)
            sent, held = [], []
            def post(route):
                sent.append(json.loads(route.request.post_data)["path"])
                route.fulfill(status=422, content_type="application/json", body='{"error": "not in this test"}')
            page.route("**/api/dirs*", lambda r: held.append(r))
            page.route("**/api/save_as", post)
            page.route("**/api/switch", post)
            for mode, want in (("save_as", os.path.join(self.top, "copy")), ("open", self.top), ("new", os.path.join(self.top, "copy"))):
                sent.clear(), held.clear()
                page.evaluate("(m) => { folderBox(m); }", mode)
                if mode != "open":
                    page.fill("#fb-name", "copy")
                page.click("#fb-ok")
                def answered():                     # (New asks first whether a project of this name is there)
                    while held:
                        held.pop().fulfill(status=422, content_type="application/json", body='{"error": "no such folder"}')
                    return sent
                self.when(page, answered)
                self.assertEqual(sent, [want], mode)
                page.evaluate("closeModal()")
            self.done(page)

    def test_nothing_is_cut_off(self):
        name = "a very long name of the recording of the second evening of the twenty-third concert, from the first piece to the last.mp4"
        self.app()
        with sync_playwright() as p:
            for size, lang in (((960, 572), "en-US"), ((1400, 900), "ja-JP")):
                page = self.page(p, lang, size)
                box = lambda s: page.locator(s).first.bounding_box()
                end = lambda b: b["x"] + b["width"]
                dialog = box(".np-dialog")
                self.assertGreaterEqual(dialog["y"], 0, size)
                self.assertLessEqual(dialog["y"] + dialog["height"], size[1], size)
                make, tpl, use = box("#np-empty"), box("#np-template"), box("#np-from-template")
                self.assertLessEqual(make["y"] + make["height"], dialog["y"] + dialog["height"], size)
                self.assertLessEqual(end(tpl), use["x"], size)              # (beside the list, not under it)
                self.assertLessEqual(end(use), end(dialog), size)
                self.assertLess(use["height"], 30, size)                    # (its words on one line)
                page.context.browser.close()
            self.s.call("/api/new", "POST", {"label": "OURS"})
            for f, to in (("film.mp4", name), ("two.mp4", "two.mp4")):
                shutil.copy(self.file(f), os.path.join(self.dir, "media", to))
            project = self.s.call("/api/state")[1]["project"]
            project["titles"] = [{"id": "t1", "name": "Film", "source": "media/two.mp4"}, {"id": "t2", "name": "Empty"}]
            self.assertEqual(self.s.call("/api/project", "PUT", {"project": project})[0], 200)
            page = self.page(p, size=(960, 572))
            self.row(page, name).click()
            page.locator("#inspector [data-act=title]").wait_for()
            at = page.evaluate("""() => { const b = document.querySelector("#inspector [data-act=title]"), r = b.getBoundingClientRect();
              return document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) === b; }""")
            self.assertTrue(at, "Add as title is out of sight")
            page.set_viewport_size({"width": 1400, "height": 900})
            page.evaluate("select('title', 't1')")
            page.locator("#mon-zoom").wait_for()
            self.assertLess(box("#mon-zoom")["width"], box("#main")["width"] / 2)
            page.evaluate("select('title', 't2')")
            page.locator("#slot-file").wait_for()
            self.assertLessEqual(end(box("#slot-choose")), end(box("#main")))
            self.done(page)

    # ------------------------------------------------------------ files brought in
    def test_a_video_dropped_on_an_empty_title_is_in_it(self):
        self.app({"titles": [{"id": "a", "name": "Part one"}, {"id": "b", "name": "Part two"}]})
        with sync_playwright() as p:
            page = self.page(p)
            # the assistant leads to the title that waits for its video, before what nothing leads to
            until(page, "S.assistProblems?.some((x) => x.warn) && document.querySelector('#assistant').innerText.includes('Part one')")
            page.click("#assistant [data-next=slot]")
            page.locator("#slot-drop").wait_for()
            self.drop(page, "#slot-drop", "photo.png", "film.mp4")
            until(page, "S.project.titles[0].source === 'media/film.mp4'")
            self.assertTrue(page.locator("#drop-overlay").is_hidden())
            until(page, "S.media.length === 2")
            # and the next one; what is chosen in the list is said with its own length
            until(page, "document.querySelector('#assistant').innerText.includes('Part two')")
            page.click("#assistant [data-next=slot]")
            page.locator("#slot-drop").wait_for()
            self.row(page, "film.mp4").click()
            until(page, "document.querySelector('.proj-preview').innerText.includes('00:00:03')")
            self.row(page, "film.mp4").drag_to(page.locator("#slot-drop"))
            until(page, "S.project.titles[1].source === 'media/film.mp4'")
            self.assertEqual(self.said, [])
            self.done(page)

    def test_every_file_that_arrived_is_in_the_list(self):
        """The first file's answer, which knows of that one alone, is made to come last."""
        self.app({})
        with sync_playwright() as p:
            page = self.page(p)
            page.evaluate("""() => { const send = XMLHttpRequest.prototype.send; let first = null, next = null, late = null;
              XMLHttpRequest.prototype.send = function (body) {
                const onload = this.onload;
                if (!first) { first = this; this.onload = () => { late = () => onload.call(this); if (next) next(); }; return send.call(this, body); }
                this.onload = () => { onload.call(this); late(); };
                const go = () => send.call(this, body);
                if (late) go(); else next = go;
              }; }""")
            self.drop(page, "#main", "film.mp4", "two.mp4")
            until(page, "S.media.length === 2 && !Object.keys(S.uploads).length")
            self.assertEqual(page.evaluate("S.media.map((m) => m.path)"), ["media/film.mp4", "media/two.mp4"])
            # and the assistant says what comes next at once
            until(page, "document.querySelector('#assistant [data-next=new_timeline]')")
            self.done(page)

    def test_files_of_the_list_go_where_they_are_dropped(self):
        self.app({}, ["film.mp4", "two.mp4", "tune.wav", "words.srt", "photo.png"])
        with sync_playwright() as p:
            page = self.page(p)
            title = lambda n=0: page.evaluate("(n) => S.project.titles[n]", n)
            drag = lambda name, to: self.row(page, name).drag_to(page.locator(to))
            # (once on a busy runner a file dropped did not arrive: what the mouse did and the app said is told then)
            page.evaluate("""() => { window.__hand = [];
                for (const w of ["pointerdown", "dragstart", "drop", "dragend"]) addEventListener(w, (e) => __hand.push(`${w} ${e.target.id || e.target.className || e.target.tagName}`), true); }""")

            def until(page, js):
                try:
                    test_assistant.until(page, js)
                except AssertionError as e:
                    raise AssertionError(f"{js}: {page.evaluate('[__hand, S.saveState, S.sel, document.querySelector(`#statusbar`)?.innerText]')}") from e
            # with no title: a sound says that it needs one, a video makes one
            drag("tune.wav", "#p-timeline")
            until(page, "document.querySelector('#st-paste')")
            self.assertEqual(page.evaluate("S.project.titles"), [])
            drag("film.mp4", "#main")
            until(page, "S.project.titles.length === 1 && S.sel.view === 'title'")
            page.locator("#tl .tl-clip").first.wait_for()
            drag("tune.wav", "#tl .tl-row.lane-audio .tl-track")
            until(page, "S.project.titles[0].audio_tracks?.length === 2")
            self.assertEqual(title()["audio_tracks"], [{}, {"source": "media/tune.wav"}])
            drag("words.srt", "#main")
            until(page, "S.project.titles[0].subtitles?.length === 1")
            # from the Finder, a sound alone on the timeline is that title's as well; beside the row of the title's own
            # sound it is music in 2.0, as it is on the Monitor
            songs = "S.project.titles[0].audio?.music?.length === %d" if page.evaluate("is2()") else "S.project.titles[0].audio_tracks.length === %d + 2"
            self.drop(page, "#tl .tl-lane.chapters", "tune.wav")
            until(page, songs % 1)
            drag("tune.wav", "#main")
            until(page, songs % 2)
            # a double click opens the title a video is, or makes it; each of these is one step of Undo
            self.row(page, "two.mp4").dblclick()
            until(page, "S.project.titles.length === 2 && S.sel.id === S.project.titles[1].id")
            self.row(page, "film.mp4").dblclick()
            until(page, "S.sel.id === S.project.titles[0].id")
            self.assertEqual(page.evaluate("[S.project.titles.length, S.undo.length]"), [2, 6])
            self.assertEqual(self.said, [])
            self.done(page)

    def test_several_files_are_chosen_as_everywhere_else(self):
        self.app({}, ["film.mp4", "two.mp4", "tune.wav", "words.srt", "photo.png"])
        with sync_playwright() as p:
            page = self.page(p, "ja-JP")
            rows = page.locator(".media-item[data-media]")
            until(page, "document.querySelectorAll('.media-item[data-media]').length === 5")
            rows.nth(1).click()
            rows.nth(3).click(modifiers=["Shift"])
            shown = rows.evaluate_all("(l) => l.map((x) => x.dataset.media)")
            self.assertEqual(page.evaluate("mediaChoice()"), shown[1:4])
            rows.nth(0).click()
            self.assertEqual(page.evaluate("mediaChoice()"), shown[:1])
            page.keyboard.press(f"{mod(page)}+a")
            self.assertEqual(page.evaluate("mediaChoice()"), shown)
            self.assertEqual(page.evaluate("String(getSelection())"), "")
            # (nor is the page marked from anywhere else, with no menu open)
            page.locator("#p-timeline").click()
            page.keyboard.press(f"{mod(page)}+a")
            self.assertEqual(page.evaluate("String(getSelection())"), "")
            # what kind of file it is, in the page's language
            rows.nth(shown.index("media/tune.wav")).click()
            page.wait_for_function("() => document.querySelector('#inspector').innerText.includes('音声 · ')")
            # a search with no result says so, and how to end it
            page.fill("#search", "zzzz")
            page.locator("#search-clear").wait_for()
            self.assertIn("zzzz", page.inner_text("#sidebar"))
            page.click("#search-clear")
            until(page, "document.querySelectorAll('.media-item[data-media]').length === 5")
            self.assertEqual(page.input_value("#search"), "")
            self.done(page)

    def test_undo_brings_a_file_taken_out_back(self):
        self.app({}, ["film.mp4", "photo.png", "tune.wav"])
        with sync_playwright() as p:
            page = self.page(p)
            names = lambda: page.evaluate("S.media.map((m) => m.path.replace('media/', '')).sort().join()")
            on_disk = lambda: ",".join(sorted(os.listdir(os.path.join(self.dir, "media"))))
            self.row(page, "film.mp4").click()
            page.click("#inspector [data-act=title]")
            until(page, "S.project.titles.length === 1")
            # (pressed while the file is still being moved: it is the last thing done all the same)
            held = []
            page.route("**/api/media_remove", lambda r: held.append(r))
            self.row(page, "photo.png").click()
            page.keyboard.press("Delete")
            self.when(page, lambda: held)
            page.keyboard.press(f"{mod(page)}+z")
            held[0].continue_()
            page.unroute("**/api/media_remove")
            until(page, "S.redo[0]?.files?.length === 1 && S.undo.length === 1 && S.media.length === 3")
            self.assertIn("photo.png", page.inner_text("#st-paste"))
            self.assertEqual((names(), on_disk()), ("film.mp4,photo.png,tune.wav",) * 2)
            self.assertEqual(page.evaluate("S.project.titles.length"), 1)
            # out again with Redo, and several at once with the button beside the words
            page.keyboard.press(f"{mod(page)}+Shift+z")
            until(page, "S.media.length === 2")
            self.assertEqual(on_disk(), "film.mp4,tune.wav")
            page.keyboard.press(f"{mod(page)}+z")
            until(page, "S.media.length === 3")
            page.locator(".media-item[data-media]").first.click()
            page.locator(".media-item[data-media]").last.click(modifiers=["Shift"])
            page.keyboard.press("Delete")
            page.locator("#st-undo").wait_for()
            self.assertEqual((names(), on_disk()), ("film.mp4",) * 2)       # (the one a title plays stays)
            page.click("#st-undo")
            until(page, "S.media.length === 3")
            self.assertEqual(on_disk(), "film.mp4,photo.png,tune.wav")
            # one of two that somebody has deleted since does not keep the other away
            page.locator(".media-item[data-media]").first.click()
            page.locator(".media-item[data-media]").last.click(modifiers=["Shift"])
            page.keyboard.press("Delete")
            until(page, "S.media.length === 1 && S.undo[S.undo.length - 1].files?.length === 2")
            first, other = [x["to"] for x in page.evaluate("S.undo[S.undo.length - 1].files")]
            os.remove(os.path.join(self.dir, first))
            asked = len(self.said)
            page.keyboard.press(f"{mod(page)}+z")
            until(page, "S.media.length === 2")
            self.when(page, lambda: len(self.said) > asked)
            gone = re.escape(os.path.basename(first))
            self.assertEqual(len(self.said), asked + 1, self.said)
            self.assertRegex(self.said[-1], f"^{gone} cannot be put back")
            self.assertEqual(on_disk(), ",".join(sorted(["film.mp4", os.path.basename(other)])))
            # the title is the step before
            page.keyboard.press(f"{mod(page)}+z")
            until(page, "!S.project.titles.length")
            self.assertEqual(len(names().split(",")), 2)
            self.done(page)

    def test_a_video_that_cannot_be_read_is_a_problem(self):
        self.app({"titles": [{"id": "t1", "name": "Cut", "source": "media/cut.mp4"}]}, ["cut.mp4"])
        with sync_playwright() as p:
            page = self.page(p, "ja-JP")
            page.locator("button#st-issues").wait_for()
            self.assertNotIn("チャプター", page.inner_text("#assistant"))
            self.assertNotIn("直すところはありません", page.inner_text("#assistant"))
            page.click("#st-issues")
            self.assertIn("cut.mp4", page.inner_text("#modal .issues"))
            page.locator("#modal [data-path='titles[0].source']").first.click()
            until(page, "document.activeElement?.dataset.k === 'source'")
            self.done(page)

    def test_what_is_not_taken_is_said_once_and_what_to_do(self):
        self.app({})
        with sync_playwright() as p:
            page = self.page(p, "ja-JP")
            self.drop(page, "#main", "写真.heic", "台本.pdf", "noending", "film.mp4")
            until(page, "S.media.length === 1 && !Object.keys(S.uploads).length")
            self.when(page, lambda: self.said)
            self.assertEqual(len(self.said), 1, self.said)
            for x in ("写真.heic", "台本.pdf", "noending", "JPEG", "フォルダー"):
                self.assertIn(x, self.said[0])
            self.assertNotIn("film.mp4", self.said[0])
            if page.context.browser.browser_type.name == "chromium":        # (a folder comes by the real drag alone)
                self.drop(page, "#main", self.files)
                self.when(page, lambda: len(self.said) > 1)
                self.assertRegex(self.said[1], os.path.basename(self.files) + r"(.|\n)*フォルダー")
            # Save as, into itself: in the page's language, with what to do
            page.evaluate("() => { folderBox('save_as'); }")
            page.locator("#fb-list .fb-item").first.wait_for()
            page.fill("#fb-name", os.path.basename(self.dir))
            page.click("#fb-ok")
            until(page, "document.querySelector('#fb-err').textContent")
            self.assertRegex(page.inner_text("#fb-err"), JA)
            self.assertNotRegex(page.inner_text("#fb-err"), "[a-z]{3}")
            self.done(page)

    # ------------------------------------------------------------ the app's words
    def test_the_words_are_the_app_s(self):
        self.app({"disc": {"label": "母の発表会 2026", "thumbnail_offset": 2, "first_play": "title:t1"},
                  "titles": [{"id": "t1", "name": "第一部", "source": "media/film.mp4", "end_action": "stop"}]}, ["film.mp4"])
        with sync_playwright() as p:
            page = self.page(p, "ja-JP")
            # the warnings in the page's language, each with the way to its place
            page.locator("#st-warnings").click()
            said = page.inner_text("#modal .issues")
            self.assertNotRegex(said, "normalised|ISO 9660 name")
            self.assertIn("2026", said)
            page.locator("#modal [data-path^='disc.label']").first.click()
            until(page, "document.activeElement?.dataset.k === 'label'")
            # a new menu is headed by the disc's name
            page.evaluate("addBlankMenu('m1')")
            self.assertEqual(page.evaluate("S.project.menus[0].texts.map((x) => x.text)"), ["母の発表会 2026"])
            self.assertLessEqual(page.evaluate("S.project.menus[0].texts[0].x"), 80)
            # a template of the same name takes the place of the old one, asked first; Enter is OK
            for n in (1, 2):
                page.evaluate("saveProjectTemplateBox()")
                page.fill("#ptpl-name", "うちの発表会")
                page.press("#ptpl-name", "Enter")
                page.locator("#modal p", has_text="うちの発表会").wait_for()
                self.assertEqual([x["name"] for x in self.s.call("/api/project_templates")[1]["templates"]], ["うちの発表会"])
                self.assertEqual(len(self.said), n - 1, self.said)
            # what comes of a template, by its names
            page.evaluate("() => { importTemplateBox(); }")
            page.locator("#imp-what p").first.wait_for()
            for box in page.locator("#modal input[type=checkbox]").all():
                box.check()
            until(page, "document.querySelector('#imp-what').innerText.includes('第一部')")
            self.assertNotRegex(page.inner_text("#imp-what"), r"first_play|thumbnail_offset|\bt1\b")
            # what a disc split in two leaves out
            page.route("**/api/split_disc", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({
                "cut": {"kind": "title", "after": "t1"},
                "discs": [{"folder": f, "titles": ["t1"], "estimated_bytes": 1, "capacity_bytes": 2, "video_bps": 3} for f in ("/a", "/b")],
                "notes": ["disc.first_play: title:t2 is on the other disc; this disc starts with title:t1"]})))
            page.evaluate("() => { splitDisc(); }")
            page.click("#split-go")
            page.locator("#split-close").wait_for()
            self.assertRegex(page.inner_text("#modal .issues"), JA)
            self.assertNotIn("other disc", page.inner_text("#modal .issues"))
            self.assertEqual(page.inner_text(".split-discs").count("第一部"), 2)
            self.done(page)

    def test_a_project_with_nothing_in_it_says_what_to_do(self):
        self.app({})
        with sync_playwright() as p:
            page = self.page(p, "ja-JP")
            until(page, "document.querySelector('#assistant [data-cmd=import_files]')")
            page.click("#st-issues")
            self.assertNotIn("titles", page.inner_text("#modal"))
            with page.expect_file_chooser():
                page.click("#modal [data-cmd=import_files]")
            self.done(page)

    def test_one_row_is_chosen_and_can_be_read(self):
        self.app({"titles": [{"id": "t1", "name": "Film", "source": "media/film.mp4"}]}, ["film.mp4", "tune.wav"])
        with sync_playwright() as p:
            page = self.page(p)
            for look, skin in (("light", "modern"), ("dark", "modern"), ("light", "classic"), ("dark", "classic")):
                page.evaluate("([l, s]) => { store.set('theme', l); store.set('skin', s); applyTheme(); select('title', 't1'); }", [look, skin])
                self.row(page, "tune.wav").click()
                here, other = page.locator(".media-item.selected"), page.locator(".proj-table .nav-item.active")
                self.assertEqual((here.count(), other.count()), (1, 1))
                ground = lambda x: x.evaluate("(e) => getComputedStyle(e).backgroundColor")
                self.assertNotEqual(ground(here), ground(other), (look, skin))
                for x in (here, other, here.locator(".c-type"), here.locator(".c-len")):
                    self.assertGreaterEqual(x.evaluate(CONTRAST), 4.5, (look, skin))
                page.evaluate("() => { document.querySelector('#drop-overlay').hidden = false; }")
                self.assertGreaterEqual(page.locator("#drop-overlay").evaluate(CONTRAST), 4.5, (look, skin))
                page.evaluate("() => { document.querySelector('#drop-overlay').hidden = true; }")
            self.done(page)


class TestRefusals(unittest.TestCase):
    """What is refused has a code, so that the page says it in its language and what to do; and a file taken out comes back."""

    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-refused-"))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.dir = os.path.join(self.top, "disc")
        os.makedirs(self.dir)
        self.s = test_gui.GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"label": "OURS"})

    def media(self):
        return sorted(os.listdir(os.path.join(self.dir, "media")))

    def write(self, *parts, data=b"x"):
        path = os.path.join(self.top, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_each_refusal_has_its_code(self):
        film = self.write("films", "a.pdf")
        self.write("full", "x.txt")
        asked = (("/api/upload?name=a.heic", "POST", {"raw": b"x"}, "file_type"),
                 ("/api/link_media", "POST", {"body": {"path": film}}, "file_type"),
                 ("/api/save_as", "POST", {"body": {"path": os.path.join(self.dir, "inside")}}, "save_as_inside"),
                 ("/api/save_as", "POST", {"body": {"path": os.path.join(self.top, "full")}}, "save_as_exists"))
        with open(os.path.join(os.path.dirname(test_gui.__file__), "..", "oncemore", "gui", "static", "app.js"), encoding="utf-8") as f:
            words = f.read()
        for path, method, how, code in asked:
            status, r = self.s.call(path, method, **how)
            self.assertIn(status, (400, 422), path)
            self.assertEqual(r.get("code"), code, (path, r))
            self.assertEqual(words.count(f" err_{code}: "), 2, code)

    def test_a_file_taken_out_is_put_back(self):
        put = lambda name: self.write("disc", "media", name)
        out = lambda name: self.s.call("/api/media_remove", "POST", {"path": "media/" + name})
        back = lambda frm, to: self.s.call("/api/media_restore", "POST", {"path": frm, "to": "media/" + to})
        put("a.png")
        code, r = out("a.png")
        self.assertEqual((code, r["to"], self.media()), (200, "removed/a.png", []))
        # its name taken meanwhile: beside the other one, and nothing is written over
        put("a.png")
        code, r2 = back(r["to"], "a.png")
        self.assertEqual((code, r2["to"], self.media()), (200, "media/a-2.png", ["a-2.png", "a.png"]))
        # only what was taken out, and only to the project's files
        self.write("other.png")
        for frm, to in (("removed/none.png", "b.png"), ("removed/../../other.png", "b.png"), ("media/a.png", "b.png")):
            self.assertNotEqual(back(frm, to)[0], 200, frm)
        self.assertEqual(self.media(), ["a-2.png", "a.png"])

    @unittest.skipIf(os.name == "nt", "links")
    def test_a_linked_recording_is_taken_out_and_the_recording_stays(self):
        film = self.write("films", "stage.mp4")
        code, r = self.s.call("/api/link_media", "POST", {"path": film})
        self.assertEqual(code, 200, r)
        code, r = self.s.call("/api/media_remove", "POST", {"path": r["path"]})
        self.assertEqual((code, self.media()), (200, []), r)
        self.assertTrue(os.path.isfile(film))
        code, r = self.s.call("/api/media_restore", "POST", {"path": r["to"], "to": "media/stage.mp4"})
        self.assertEqual((code, self.media()), (200, ["stage.mp4"]), r)
        self.assertEqual(os.path.realpath(os.path.join(self.dir, "media", "stage.mp4")), os.path.realpath(film))


if __name__ == "__main__":
    unittest.main()
