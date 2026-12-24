"""What is seen can be pressed (DECISIONS §469): on every view, a name, a file,
a time or a folder of the project that is shown leads to where it is changed."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from tests import test_gui
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

# every text on the page that shows a value of the project (`words`, or a time)
# and does nothing when pressed: neither it nor what it is in is a control, can
# be dragged, or has a pointer of its own
DEAD = r"""(words) => {
  const control = (e) => { for (let x = e; x && x !== document.body; x = x.parentElement) {
      if (/^(BUTTON|A|INPUT|SELECT|TEXTAREA|LABEL|SUMMARY|OPTION|VIDEO)$/.test(x.tagName) || x.draggable || x.isContentEditable) return true;
      // (rows of the project's list, and the timeline's pictures and ruler, have the Mac's arrow and are pressed)
      if (x.matches(".prow[data-view], .prow[data-media], .tl-lane.video, .tl-ruler")) return true;
      if (!/^(auto|default)$/.test(getComputedStyle(x).cursor)) return true; }
    return false; };
  const out = [];
  for (const e of document.querySelectorAll("body *")) {
    const own = [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(" ").trim();
    if (!own || !(words.some((w) => own.includes(w)) || /^\d\d:\d\d(:\d\d)?([.:;]\d+)?$/.test(own))) continue;
    const r = e.getBoundingClientRect();
    if (r.width < 4 || r.height < 4 || r.right < 0 || r.bottom < 0 || r.x > innerWidth || r.y > innerHeight) continue;
    // (a sentence about it is not it: hints, the assistant's line with its buttons beside it)
    if (e.closest(".hint:not([data-seen]):not(#sim-log), .as-line, .next-step, .popup, h2, .tl-empty, .monitor.empty")) continue;
    // (the box of what is chosen in the project's list: its name and picture are pressed, the rest says what it is)
    if (e.closest(".proj-preview .info") && e.tagName === "SPAN") continue;
    if (!control(e)) out.push(own.slice(0, 80) + "  <" + e.tagName.toLowerCase() + "." + e.className + "#" + e.id + ">");
  }
  return out; }"""


def make_project(folder):
    media = os.path.join(folder, "media")
    os.makedirs(media)
    ff = ["ffmpeg", "-v", "error", "-y"]
    for name, freq in (("one.mp4", 440), ("two.mp4", 660)):
        subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc=s=160x90:r=25:d=12", "-f", "lavfi", "-i", f"sine={freq}:duration=12",
                             "-c:v", "mpeg4", "-g", "25", "-c:a", "aac", os.path.join(media, name)], check=True)
    subprocess.run(ff + ["-f", "lavfi", "-i", "color=c=teal:s=320x180", "-frames:v", "1", os.path.join(media, "photo.png")], check=True)
    subprocess.run(ff + ["-f", "lavfi", "-i", "sine=330:duration=12", os.path.join(media, "talk.wav")], check=True)
    with open(os.path.join(media, "words.srt"), "w", encoding="utf-8") as f:
        f.write("1\n00:00:01,000 --> 00:00:03,000\nHello\n")
    d = {"version": 1, "disc": {"label": "MYDISC", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:main"},
         "titles": [
             {"id": "t1", "name": "Concert", "source": "media/one.mp4", "end_action": "menu:main", "auto_chapter_menu": True,
              "chapters": [{"time": 0, "name": "Opening"}, {"time": 6, "name": "Finale"}],
              "audio_tracks": [{}, {"source": "media/talk.wav", "lang": "en"}], "subtitles": [{"file": "media/words.srt", "lang": "en"}]},
             {"id": "t2", "name": "Joined", "clips": [{"source": "media/one.mp4", "out": 4}, {"source": "media/two.mp4", "out": 4}],
              "end_action": "menu:main"},
             {"id": "t3", "name": "Pictures", "end_action": "menu:main", "slideshow": {"slides": [{"image": "media/photo.png", "duration": 3}, {"image": "media/photo.png", "duration": 3}]}}],
         "playlists": [{"id": "best", "name": "Highlights reel", "items": ["t1:2", "t2"], "end_action": "menu:main"}],
         "menus": [{"id": "main", "texts": [{"text": "Welcome", "x": 100, "y": 60}],
                    "buttons": [{"id": "play", "label": "PLAY", "x": 120, "y": 260, "action": "title:t1"},
                                {"id": "ch", "label": "CHAPTERS", "x": 120, "y": 310, "action": "menu:chapters_t1"},
                                {"id": "j", "label": "JOINED", "x": 120, "y": 360, "action": "title:t2"},
                                {"id": "s", "label": "SHOW", "x": 420, "y": 260, "action": "title:t3"},
                                {"id": "b", "label": "BEST", "x": 420, "y": 310, "action": "playlist:best"}]}]}
    with open(os.path.join(folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
        json.dump(d, f)


# what is read or pressed and does not fit into its panel: the edge of the panel cuts it (§569)
CUT = """() => { const out = [], seen = (e) => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1 && e.checkVisibility({ visibilityProperty: true }); };
  for (const e of document.querySelectorAll('button, label, select, input, summary, a, h2, h3, .hint')) {
    if (!seen(e)) continue;
    let a = e.parentElement;
    while (a && a !== document.body && getComputedStyle(a).overflowX === 'visible') a = a.parentElement;
    const inside = a && a !== document.body, r = e.getBoundingClientRect(), end = inside ? a.getBoundingClientRect().left + a.clientLeft + a.clientWidth : innerWidth;
    if (r.left < end && r.right > end + 1.5) out.push(`${(e.textContent || e.id).trim().slice(0, 50)} +${Math.round(r.right - end)} in ${inside ? a.id || a.className : 'body'}`);
  }
  return out; }"""


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestSeen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="oncemore-seen-")
        cls.addClassCleanup(shutil.rmtree, cls.dir, ignore_errors=True)
        make_project(cls.dir)
        cls.server = test_gui.GuiServer(cls.dir)
        cls.addClassCleanup(cls.server.close)

    def open(self, p):
        browser = test_gui.TestGuiBrowser.launch(None, p)
        page = browser.new_page(viewport={"width": 1500, "height": 1000}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(page, "S.project && S.project.titles.length === 3")
        return browser, page, errors

    WORDS = ["MYDISC", "Concert", "Joined", "Pictures", "Highlights reel", "Opening", "Finale", "Welcome", "one.mp4", "two.mp4",
             "photo.png", "talk.wav", "words.srt", "oncemore-seen-"]
    # each view, and what is there when it is drawn
    VIEWS = [("select('disc')", "#inspector [data-k=label]"), ("select('title', 't1')", "#tl .tl-clip.sub"), ("select('title', 't2')", "#tl .tl-clip.clip"),
             ("select('title', 't3')", "#main .monitor-extra, #main .slides, #main .card"), ("select('playlist', 'best')", "#main .card, #main ul"),
             ("select('menu', 'main')", "#stage .el"), ("select('menu', 'chapters_t1')", "#stage .ch-spot"), ("select('flow')", "#main svg"),
             ("select('build')", "#outpath"), ("select('sim')", "#sim-log [data-seen]")]

    def test_every_value_shown_can_be_pressed(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            dead = {}
            for lang in ("en", "ja"):
                page.evaluate("(l) => { LANG = l; renderAll(); }", lang)
                for js, there in self.VIEWS:
                    page.evaluate("() => { " + js + " }")
                    page.locator(there).first.wait_for(timeout=60000)
                    found = page.evaluate(DEAD, self.WORDS)
                    if found:
                        dead[f"{lang} {js}"] = found
            self.assertEqual(dead, {}, json.dumps(dead, indent=1, ensure_ascii=False))
            self.assertEqual(errors, [])
            browser.close()

    def test_nothing_is_cut_at_the_edge_of_its_panel(self):
        # in the app's smallest window (macos/Oncemore/main.swift)
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.set_viewport_size({"width": 960, "height": 600})
            cut = {}
            for lang in ("en", "ja"):
                page.evaluate("(l) => { LANG = l; renderAll(); }", lang)
                for js, there in self.VIEWS:
                    page.evaluate("() => { " + js + " }")
                    page.locator(there).first.wait_for(timeout=60000)
                    found = page.evaluate(CUT)
                    if found:
                        cut[f"{lang} {js}"] = found
            self.assertEqual(cut, {}, json.dumps(cut, indent=1, ensure_ascii=False))
            self.assertEqual(errors, [])
            browser.close()

    def test_a_press_leads_there(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            focus = "document.activeElement"
            page.evaluate("select('title', 't1')")
            page.locator("#tl .tl-clip.sub").first.wait_for(timeout=60000)
            # a time shown is typed over; the length goes to the end
            for shown in ("#tl-tc", "#tc"):
                page.click(shown)
                until(page, f"{focus}?.id === 'tc-input'")
                page.evaluate("document.activeElement.blur()")
            page.click("#tl-len")
            until(page, "S.playhead.t1 > 11")
            page.keyboard.press("Escape")
            # the number of the chapter in view: its small editor
            page.click("#mon-ch")
            page.locator("#ch-edit").wait_for()
            self.assertEqual(page.input_value("#ch-edit-text"), "Finale")
            page.keyboard.press("Escape")
            page.locator("#ch-edit").wait_for(state="detached")
            # the names and files, to their fields
            for shown, field in ((".meta-line b", "[data-k=name]"), (".meta-line .muted", "[data-k=source]"), (".proj-preview .info b", "[data-k=name]"),
                                 (".tl-row.lane-title .tl-label", "[data-k=source]"), (".lane-audio .tl-label >> nth=1", "[data-track='1'] *"),
                                 (".tl-clip.audio >> nth=0", "[data-track='0'] *"), (".lane-subtitle .tl-label", "[data-sub='0'] *"), ("#disc-name span", "[data-k=label]")):
                page.evaluate("select('title', 't1')")
                page.locator(shown).first.wait_for(timeout=60000)
                page.click(shown)
                page.wait_for_function("(sel) => document.activeElement?.matches('#inspector ' + sel)", arg=field)
            # with the keyboard, and Space does not play the title
            page.evaluate("select('title', 't1')")
            page.locator(".meta-line b").focus()
            page.keyboard.press("Space")
            until(page, f"{focus}?.matches('#inspector [data-k=name]')")
            self.assertEqual(page.locator("#play .sr").inner_text(), "Play")
            # the picture with a play mark in the project's list plays
            page.click(".proj-preview .thumb")
            page.locator("#play", has_text="Pause").wait_for(timeout=60000)
            page.click("#play")
            # the empty part of a chapter menu's picture: its background
            page.evaluate("select('menu', 'chapters_t1')")
            page.locator("#stage .ch-spot").first.wait_for(timeout=60000)
            # (with a chapter's small editor open, the press only closes that)
            page.locator("#stage .ch-spot[data-spot]").first.click()
            page.locator("#ch-edit").wait_for()
            page.click("#stage", position={"x": 5, "y": 5})
            page.locator("#ch-edit").wait_for(state="detached")
            self.assertEqual(page.evaluate("S.sel.view"), "menu")
            page.locator("#stage .ch-spot").first.wait_for(timeout=60000)
            page.click("#stage", position={"x": 5, "y": 5})
            until(page, f"{focus}?.id === 'cm-bg'")
            # what Try the disc says it went through opens it
            page.evaluate("select('sim')")
            page.locator("#sim-log [data-seen]").first.click()
            until(page, "S.sel.view === 'menu' && S.sel.id === 'main'")
            # Build's folder is changed in its field
            page.evaluate("select('build')")
            page.click("#outpath")
            until(page, f"{focus}?.id === 'outfolder'")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
