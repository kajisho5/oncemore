"""What is seen can be pressed, and what is one for all can be one for each (DECISIONS §471)."""

import copy
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import convertmenu
from oncemore.project import ProjectError, build_project, page_spec
from tests import test_gui
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


def project(spec=True, chapters=8):
    return {"version": 1, "disc": {"label": "PAGES", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:main"},
            "titles": [{"id": "t1", "name": "Show", "source": "media/one.mp4", "end_action": "menu:main", "auto_chapter_menu": spec,
                        "chapters": [{"time": i, "name": f"Act {i + 1}"} for i in range(chapters)]}],
            "menus": [{"id": "main", "buttons": [{"id": "play", "label": "PLAY", "x": 120, "y": 260, "action": "title:t1"}]}]}


class TestPages(unittest.TestCase):
    """auto_chapter_menu.pages: what a page has of its own"""

    def menus(self, spec, **disc):
        d = project(spec)
        d["disc"].update(disc)
        p = build_project(d, "/x/project.oncemore.json", check_files=False)
        return d, [m for m in p.menus if m.generated]

    def test_a_page_s_own_over_the_menu_s(self):
        _, (a, b) = self.menus({"background": "media/all.png", "audio": "media/all.wav", "title": "All", "pages": [
            None, {"background": "media/two.png", "audio": None, "title": "Second", "background_color": "#112233", "select_color": "#445566"}]})
        self.assertEqual([os.path.basename(m.background) for m in (a, b)], ["all.png", "two.png"])
        self.assertEqual([a.audio and os.path.basename(a.audio), b.audio], ["all.wav", None])
        self.assertEqual([m.texts[0].text.split("  ")[0] for m in (a, b)], ["All", "Second"])
        self.assertEqual((b.background_color, b.select_color), ("#112233", "#445566"))
        self.assertNotEqual(a.select_color, b.select_color)

    def test_a_picture_of_its_own_is_not_under_the_menu_s_video(self):
        _, (a, b) = self.menus({"background_video": "media/one.mp4", "pages": [{"background": "media/p.png"}]})
        self.assertIsNone(a.background_video)
        self.assertTrue(b.background_video.endswith("one.mp4"))

    def test_a_page_the_chapters_do_not_reach_waits(self):
        _, menus = self.menus({"pages": [None, None, None, {"background": "media/p.png"}]})
        self.assertEqual([m.background for m in menus], [None, None])

    def test_none_over_the_disc_s(self):
        _, menus = self.menus({"background_video": None}, chapter_menu={"background_video": "media/one.mp4"})
        self.assertEqual([m.background_video for m in menus], [None, None])

    def test_the_disc_has_no_pages(self):
        with self.assertRaises(ProjectError) as e:
            self.menus(True, chapter_menu={"pages": [{"background": "media/p.png"}]})
        self.assertIn("disc.chapter_menu.pages", str(e.exception.issues))

    def test_a_missing_file_is_said_at_its_page(self):
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(ProjectError) as e:
            build_project(project({"pages": [None, {"background": "media/gone.png"}]}), os.path.join(folder, "p.json"))
        self.assertIn("titles[0].auto_chapter_menu.pages[1].background", str(e.exception.issues))

    def test_converted_menus_keep_each_page_s(self):
        spec = {"background": "media/all.png", "pages": [None, {"background": "media/two.png", "title": "Second"}]}
        d, before = self.menus(spec)
        new, report = convertmenu.convert(copy.deepcopy(d), "t1", "/x/project.oncemore.json")
        made = [m for m in new["menus"] if m["id"] in report["menus"]]
        self.assertEqual([m["background"] for m in made], ["media/all.png", "media/two.png"])
        self.assertEqual([m["texts"][0]["text"] for m in made], [m.texts[0].text for m in before])

    def test_page_spec_leaves_the_settings_alone(self):
        spec = {"background_video": "v", "pages": [{"background": "b"}]}
        self.assertEqual(page_spec(spec, 0), {"background": "b"})
        self.assertEqual(page_spec(spec, 5), {"background_video": "v"})
        self.assertEqual(spec, {"background_video": "v", "pages": [{"background": "b"}]})


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestTouch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-touch-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        media = os.path.join(self.dir, "media")
        os.makedirs(media)
        ff = ["ffmpeg", "-v", "error", "-y"]
        subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc=s=160x90:r=25:d=9", "-f", "lavfi", "-i", "sine=440:duration=9",
                             "-c:v", "mpeg4", "-g", "25", "-c:a", "aac", os.path.join(media, "one.mp4")], check=True)
        self.pics = {}
        for name, colour in (("red", "red"), ("green", "lime")):
            self.pics[name] = os.path.join(tempfile.mkdtemp(dir=self.dir), f"{name}.png")
            subprocess.run(ff + ["-f", "lavfi", "-i", f"color=c={colour}:s=320x180", "-frames:v", "1", self.pics[name]], check=True)
        with open(os.path.join(self.dir, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump(project(), f)
        self.server = test_gui.GuiServer(self.dir)
        self.addCleanup(self.server.close)

    def open(self, p):
        browser = test_gui.TestGuiBrowser.launch(None, p)
        page = browser.new_page(viewport={"width": 1500, "height": 1000}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(page, "S.project && S.project.titles.length === 1")
        return browser, page, errors

    CM = "S.project.titles[0].auto_chapter_menu"

    def bring(self, page, button, path):
        with page.expect_file_chooser() as fc:
            page.click(button)
        fc.value.set_files(path)

    def test_the_background_is_set_where_it_is_seen(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("select('menu', 'chapters_t1_2')")
            page.locator("#stage .ch-spot").first.wait_for()
            # the empty part of the picture: the background, on the same page
            box = page.locator("#stage").bounding_box()
            page.mouse.click(box["x"] + box["width"] - 8, box["y"] + box["height"] - 8)
            until(page, "document.activeElement?.id === 'cm-bg'")
            self.assertEqual(page.evaluate("S.sel.id"), "chapters_t1_2")
            # a file that is not in the project yet, for every page
            self.bring(page, "#cm-bg + [data-bring]", self.pics["red"])
            until(page, f"{self.CM}.background === 'media/red.png'")
            # another for this page alone
            page.check("#cm-scope [value=page]")
            until(page, "document.querySelector('#cm-bg').value === '__same__'")
            self.bring(page, "#cm-bg + [data-bring]", self.pics["green"])
            until(page, f"{self.CM}.pages?.[1]?.background === 'media/green.png'")
            self.assertEqual(page.evaluate(self.CM), {"background": "media/red.png", "pages": [None, {"background": "media/green.png"}]})
            # its heading too, typed where it is
            page.locator("#stage [data-word=title]").click()
            self.assertTrue(page.is_checked("#ch-edit-page"))
            page.fill("#ch-edit-text", "Second half")
            page.keyboard.press("Enter")
            until(page, f"{self.CM}.pages[1].title === 'Second half'")
            # for every page again: said, and one Undo brings the page's own back
            page.check("#cm-scope [value=all]")
            until(page, "document.querySelector('#cm-bg').value === 'media/red.png'")
            self.assertIn("1 pages have one of their own", page.inner_text("#cm-look"))
            page.select_option("#cm-bg", "media/green.png")
            until(page, f"{self.CM}.background === 'media/green.png' && !{self.CM}.pages[1].background")
            self.assertIn("All pages are the same now", page.inner_text("#statusbar"))
            page.evaluate("undo()")
            until(page, f"{self.CM}.pages[1].background === 'media/green.png'")
            self.assertEqual(errors, [])
            browser.close()

    def test_places_with_nothing_open_open_something(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("select('disc')")
            page.locator("#main .monitor.empty [data-open-id=t1]").click()
            until(page, "S.sel.view === 'title' && S.sel.id === 't1'")
            page.locator("#layers [data-open-id=main]").click()
            until(page, "S.sel.view === 'menu' && S.sel.id === 'main'")
            self.assertEqual(errors, [])
            browser.close()

    def test_the_picture_of_the_monitor_plays(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("select('title', 't1')")
            page.locator("#frame").wait_for()
            page.evaluate("() => { window.pressed = 0; document.querySelector('#play').addEventListener('click', () => { window.pressed++; }); }")
            page.locator("#frame").click()
            self.assertEqual(page.evaluate("window.pressed"), 1)
            self.assertEqual(errors, [])
            browser.close()

    def test_the_preview_s_screen_is_opened_to_edit(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            for press in ("#sim-edit", "#sim-screen"):
                page.evaluate("select('sim')")
                page.locator("#sim-status [data-seen]").first.wait_for()
                if press == "#sim-edit":
                    page.click(press)
                else:
                    page.locator(press).dblclick(position={"x": 5, "y": 5})
                until(page, "S.sel.view === 'menu' && S.sel.id === 'main'")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
