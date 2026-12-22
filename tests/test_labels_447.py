"""Labels broken before a bracket, and the colours where they are looked for
(DECISIONS §447)."""
import json
import os
import shutil
import tempfile
import unittest

from oncemore import project as P
from tests import test_assistant, test_gui
from tests.test_assistant import sync_playwright


class TestWholeBracket(unittest.TestCase):
    def broken(self, first, text, width=20):
        return P._whole_bracket(first, text, len, width)

    def test_before_the_bracket(self):
        self.assertEqual(self.broken("36. KIDS 『RUN3\nBLOCK』", "36. KIDS 『RUN3 BLOCK』"), "36. KIDS\n『RUN3 BLOCK』")
        self.assertEqual(self.broken("a (b\nc)", "a (b c)"), "a\n(b c)")

    def test_left_as_it_is(self):
        for wrapped, text in (("36. 『RUN3』 BIG\nSHOW", "36. 『RUN3』 BIG SHOW"),       # not inside
                              ("『RUN3\nBLOCK』", "『RUN3 BLOCK』"),                    # nothing before it
                              ("a 『" + "b" * 9 + "\n" + "c" * 15 + "』", "a 『" + "b" * 9 + " " + "c" * 15 + "』"),  # does not fit
                              ("one line 『x』", "one line 『x』")):
            self.assertEqual(self.broken(wrapped, text), wrapped)

    def test_a_chapter_menu(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        os.makedirs(os.path.join(d, "media"))
        open(os.path.join(d, "media", "a.mp4"), "wb").close()

        def label(name):
            data = {"version": 1, "disc": {"label": "X", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t"},
                    "titles": [{"id": "t", "source": "media/a.mp4", "chapters": [{"time": 0, "name": name}, 5],
                                "auto_chapter_menu": {"chapters_per_page": 6, "label_size": 12}}], "menus": []}
            path = os.path.join(d, "project.oncemore.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
            project = P.load_project(path)
            self.title = project.titles[0]
            return project.menus[0].buttons[0].label
        self.assertEqual(label("36. A-KEY KIDS選抜 『RUN3 BLOCK』"), "36. A-KEY KIDS選抜\n『RUN3 BLOCK』")
        # a break of the person's own is where it breaks, short or long (§448)
        self.assertEqual(label("Red\nBlue"), "Red\nBlue")
        self.assertEqual(label("36. A-KEY\nKIDS選抜 『RUN3』"), "36. A-KEY\nKIDS選抜 『RUN3』")
        self.assertEqual(self.title.chapter_names[0], "36. A-KEY KIDS選抜 『RUN3』")
        # and stays there when a line is too long: that line is cut (§454)
        first, second = label("36. A-KEY\n" + "『STAY REAL FLAVA』" * 6).split("\n")
        self.assertEqual(first, "36. A-KEY")
        self.assertTrue(second.startswith("『STAY REAL") and second.endswith("..."), second)


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestColoursInProperties(unittest.TestCase):
    setUp = test_assistant.TestAssistant.setUp
    open = test_assistant.TestAssistant.open
    project = test_assistant.TestAssistant.project

    def test_selected_colour_of_a_button_and_a_chapter_menu(self):
        change = """([box, v]) => { const x = document.querySelector(box + ' [data-cs=highlight_color]'); x.value = v; x.onchange(); }"""
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("select('menu', 'menu1'); S.element = {kind: 'button', i: 0}; S.sels = [S.element]; renderInspector()")
            page.evaluate(change, ["#btn-colours", "#00ffff"])
            self.assertEqual(next(m for m in self.project(page)["menus"] if m["id"] == "menu1")["highlight_color"], "#00FFFF")
            page.evaluate("select('title', 't1')")
            page.locator("#cm-colours").wait_for()
            page.evaluate(change, ["#cm-colours", "#ff00ff"])
            test_assistant.until(page, "S.project.titles[1].auto_chapter_menu.highlight_color === '#FF00FF'")
            self.assertEqual(self.project(page)["titles"][1]["auto_chapter_menu"], {"chapters_per_page": 8, "highlight_color": "#FF00FF"})
            self.assertEqual(errors, [])
            browser.close()

    def test_a_label_broken_where_it_is_seen(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("select('menu', 'chapters_t1_2')")
            spot = page.locator("#stage .ch-spot[data-spot='8']")
            spot.wait_for(timeout=120000)
            spot.click()
            text = page.locator("#ch-edit-text")
            self.assertEqual(text.input_value(), "09. Dance 9")
            text.fill("09. Dance\nnine")
            page.click("#ch-edit-ok")
            test_assistant.until(page, "S.project.titles[1].chapters[8].name.includes('nine')")
            got = self.project(page)
            self.assertEqual(got["titles"][1]["chapters"][8]["name"], "09. Dance\nnine")
            # the button of the list of names follows, on one line
            labels = [b.get("label", "") for m in got["menus"] for b in m["buttons"] if b["action"] == "chapter:t1:9"]
            self.assertTrue(labels and all("nine" in x and "\n" not in x for x in labels), labels)
            # another edit of the chapters keeps the break
            page.evaluate("commit((q) => { const x = q.titles[1], l = chapterEntries(x); l[0].name = 'First'; setChapters(x, l); })")
            self.assertEqual(self.project(page)["titles"][1]["chapters"][8]["name"], "09. Dance\nnine")
            # its number in the timeline opens the same editor; a press elsewhere keeps the name
            page.evaluate("select('title', 't1')")
            number = page.locator(".tl-chapter[data-tlch='2'] span")
            number.wait_for(timeout=60000)
            number.click(position={"x": 4, "y": 6})
            page.locator("#ch-edit-text").fill("Third\none")
            page.mouse.click(700, 8)
            test_assistant.until(page, "S.project.titles[1].chapters[2].name === 'Third\\none'")
            self.assertEqual(page.locator("#ch-edit").count(), 0)
            # a chapter named with a number that is taken: the numbers after it follow, in one step (§450)
            page.evaluate("""commit((q) => { const x = q.titles[1], l = chapterEntries(x);
                ['01. a', '', '02. b', 'interval', '03. c\\nd', '10. e'].forEach((n, k) => { l[k].name = oneLine(n); l[k].broken = n.includes('\\n') ? n : undefined; });
                setChapters(x, l); })""")
            page.locator(".tl-chapter[data-tlch='1'] span").click(position={"x": 4, "y": 6})
            self.assertTrue(page.locator("#ch-edit-follow").is_hidden())
            page.locator("#ch-edit-text").fill("02. new")
            self.assertTrue(page.locator("#ch-edit-numbers").is_checked())
            self.assertIn("02→03 … 03→04", page.inner_text("#ch-edit-follow"))
            page.click("#ch-edit-ok")
            test_assistant.until(page, "S.project.titles[1].chapters[1].name === '02. new'")
            names = [c.get("name") if isinstance(c, dict) else None for c in self.project(page)["titles"][1]["chapters"][:6]]
            self.assertEqual(names, ["01. a", "02. new", "03. b", "interval", "04. c\nd", "10. e"])
            page.evaluate("undo()")
            self.assertEqual(self.project(page)["titles"][1]["chapters"][2]["name"], "02. b")
            # a title made of clips while its timeline waits for the video: the old drawing stops
            page.evaluate("""async () => {
                const ti = S.project.titles[1], drawing = renderTimeline(), source = ti.source;
                delete ti.source; ti.clips = [{ source }];
                try { await drawing; } finally { ti.source = source; delete ti.clips; }
            }""")
            # the hint of the clips is not squeezed over the list of chapters
            self.assertLess(page.locator("#clip-box").bounding_box()["height"], 160)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
