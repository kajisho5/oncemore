"""§338 in the app: bulk actions where a setting was item by item, and
defaults the items follow (issues #232-#252)."""

import json
import os
import shutil
import tempfile
import unittest

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

SRT = "1\n00:00:01,000 --> 00:00:02,000\nHello\n"


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp338(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-338-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")
        for n in ("en.srt", "ja.srt"):
            with open(os.path.join(self.dir, "media", n), "w", encoding="utf-8") as f:
                f.write(SRT)

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def open(self, p, view):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors

    def until(self, page, test, what, n=150):
        for _ in range(n):
            try:
                if test(self.project()):
                    return
            except (KeyError, IndexError, TypeError, ValueError):
                pass
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def commit(self, page, js):
        page.evaluate(f"commit((p) => {{ {js} }}); renderAll();")

    # #250 Show all / Hide others, #232 lettering of several at once
    def test_layers_and_multi_style(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            rows = page.locator("#layers .layer-row[data-lk=button]")
            rows.nth(2).wait_for(timeout=60000)
            self.assertTrue(page.locator("#layers-show-all").is_disabled())
            rows.nth(0).click()
            page.click("#layers-hide-others")
            self.until(page, lambda pr: [b.get("hidden") for b in pr["menus"][0]["buttons"]] == [None, True, True]
                       and pr["menus"][0]["texts"][0].get("hidden"), "others hidden")
            page.click("#layers-show-all")
            self.until(page, lambda pr: not any(x.get("hidden") for x in pr["menus"][0]["buttons"] + pr["menus"][0]["texts"]),
                       "all shown")
            # several selected: one size and colour for the lettered ones
            rows.nth(0).click()
            rows.nth(1).click(modifiers=["Shift"])
            page.locator("#layers .layer-row[data-lk=text]").first.click(modifiers=["Shift"])
            page.locator("#ms-size").fill("40")
            page.locator("#ms-size").dispatch_event("change")
            self.until(page, lambda pr: [b.get("size") for b in pr["menus"][0]["buttons"]] == [40, 40, None]
                       and pr["menus"][0]["texts"][0]["size"] == 40, "sizes")
            page.evaluate("""() => { const c = document.querySelector('#ms-color'); c.value = '#112233';
                c.dispatchEvent(new Event('change')); }""")
            self.until(page, lambda pr: [b.get("color") for b in pr["menus"][0]["buttons"]] == ["#112233", "#112233", None],
                       "colours")
            self.assertEqual(errors, [])
            browser.close()

    # #251 one chapter-names switch, #249 Export all, #242 probed streams
    def test_timeline_bulk(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.locator("#p-timeline .tl-chapter").first.wait_for(timeout=60000)
            page.evaluate("runCommand('chapter_names')")
            page.locator(".ch-name").first.wait_for()
            page.click(".nav-item[data-view=title][data-id=t2]")
            page.wait_for_timeout(500)
            self.assertTrue(page.evaluate("chapterNamesOn('t2')"))
            page.locator(".ch-name").first.wait_for()
            # export every subtitle track at once
            self.commit(page, "p.titles[1].subtitles = [{file: 'media/en.srt'}, {file: 'media/ja.srt', lang: 'ja'}];")
            page.evaluate("exportSubtitlesBox('srt')")
            page.click("#exsub-all")
            page.locator("#ex-reveal").wait_for(timeout=60000)
            self.assertEqual(sorted(os.listdir(os.path.join(self.dir, "exports"))), ["en.srt", "ja.srt"])
            page.evaluate("closeModal()")
            # Add audio track: the source's streams listed; Add all takes those not yet there
            page.evaluate("addAudioTrackBox()")
            page.locator("select#at-pick").wait_for(timeout=60000)
            self.assertIn("(already a track)", page.locator("select#at-pick option").nth(1).inner_text())
            page.select_option("#at-pick", "0")
            self.assertEqual(page.input_value("#at-stream"), "0")
            self.assertTrue(page.locator("#at-all").is_disabled())        # (one stream, already there)
            self.assertEqual(errors, [])
            browser.close()

    # #238 each as a title
    def test_each_as_title(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.evaluate("S.mediaSels = ['media/sample_a.mp4', 'media/sample_b.mp4']; S.selectedMedia = 'media/sample_b.mp4'; renderInspector();")
            page.click("#each-title")
            self.until(page, lambda pr: [t.get("source") for t in pr["titles"][2:]] == ["media/sample_a.mp4", "media/sample_b.mp4"],
                       "two titles")
            self.assertEqual(errors, [])
            browser.close()

    # #236 a join for every join, #237 seconds for every picture, #247 a slide's own zoom
    def test_clips_and_slides(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t2]")
            self.commit(page, """p.titles[1].clips = [{source: 'media/sample_a.mp4'}, {source: 'media/sample_b.mp4'},
                {source: 'media/menu_bg.png', duration: 3}, {source: 'media/menu_bg.png'}]; delete p.titles[1].source;
                p.titles.push({id: 's1', name: 'S', chapters: ['00:00:00'], slideshow: {slides: [{image: 'media/menu_bg.png', duration: 2},
                {image: 'media/menu_bg.png'}, {image: 'media/menu_bg.png'}]}});""")
            row0 = page.locator("#clip-box tr[data-clip='0']")
            row0.locator("[data-ctr]").wait_for(timeout=60000)
            row0.locator("[data-ctr]").select_option("fade")
            self.until(page, lambda pr: pr["titles"][1]["clips"][0].get("transition") == "fade", "a fade")
            page.locator("#clip-box tr[data-clip='0'] [data-ctall]").click()
            self.until(page, lambda pr: [c.get("transition") for c in pr["titles"][1]["clips"]] == ["fade", "fade", "fade", None],
                       "every join")
            page.locator("#clip-box tr[data-clip='2'] [data-cdall]").click()
            self.until(page, lambda pr: pr["titles"][1]["clips"][3].get("duration") == 3, "every picture")
            page.evaluate("select('title', 's1')")
            page.locator("[data-slide='0'] [data-sdall]").click()
            self.until(page, lambda pr: [s.get("duration") for s in pr["titles"][2]["slideshow"]["slides"]] == [2, 2, 2],
                       "every slide")
            page.locator("[data-slide='1'] select[data-f=pan_zoom]").select_option("in")
            self.until(page, lambda pr: pr["titles"][2]["slideshow"]["slides"][1].get("pan_zoom") == {"direction": "in"},
                       "own zoom")
            page.locator("[data-slide='1'] select[data-f=pan_zoom]").select_option("off")
            self.until(page, lambda pr: pr["titles"][2]["slideshow"]["slides"][1].get("pan_zoom") is False, "no zoom")
            page.locator("[data-slide='1'] select[data-f=pan_zoom]").select_option("")
            self.until(page, lambda pr: "pan_zoom" not in pr["titles"][2]["slideshow"]["slides"][1], "the slideshow's")
            self.assertEqual(errors, [])
            browser.close()

    # #245 keys for all, #252 web quality, #240 the disc's sound, #234 a track's look, #235 chapter menus
    def test_title_defaults(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.locator("#inspector [data-uop=next]").check()
            self.until(page, lambda pr: pr["titles"][0]["prohibit"] == ["next"], "own")
            page.click("#inspector [data-uopall=title]")
            self.until(page, lambda pr: pr["titles"][1].get("prohibit") == ["next"], "all titles")
            # web quality of this title
            page.evaluate("titleFieldsBox('transcode_settings')")
            page.fill("#tf-webq", "17")
            page.locator("#tf-webq").dispatch_event("change")
            self.until(page, lambda pr: pr["titles"][0]["web_quality"] == 17, "web quality")
            page.evaluate("closeModal()")
            # the disc's sound: a title that says nothing follows it, and can go back to it
            self.commit(page, "delete p.titles[0].audio; p.disc.audio = {codec: 'lpcm', loudness: -23};")
            codec = page.locator("#inspector select[data-k='audio.codec']")
            self.assertEqual(codec.input_value(), "__none__")
            self.assertIn("LPCM", codec.locator("option").first.inner_text())
            self.assertEqual(page.locator("#ti-loud").input_value(), "__none__")
            page.locator("#ti-loud").select_option("off")
            self.until(page, lambda pr: "loudness" in pr["titles"][0]["audio"] and pr["titles"][0]["audio"]["loudness"] is None,
                       "as recorded")
            # a subtitle track's own size
            self.commit(page, "p.titles[0].subtitles = [{file: 'media/en.srt'}];")
            inp = page.locator("#inspector [data-sub='0'] input[data-k='style.size']")
            inp.fill("44")
            inp.dispatch_event("change")
            self.until(page, lambda pr: pr["titles"][0]["subtitles"][0]["style"] == {"size": 44}, "track size")
            page.locator("#inspector [data-sub='0'] select[data-k='style.align']").select_option("left")
            self.until(page, lambda pr: pr["titles"][0]["subtitles"][0]["style"] == {"size": 44, "align": "left"}, "align")
            # the chapter menu's look for every title
            self.commit(page, "p.titles[0].auto_chapter_menu = {id: 'chapters', back: 'menu:main', label_size: 18, chapters_per_page: 4};")
            page.click("#cm-to-disc")
            self.until(page, lambda pr: pr["disc"].get("chapter_menu") == {"label_size": 18, "chapters_per_page": 4}
                       and pr["titles"][0]["auto_chapter_menu"] == {"id": "chapters", "back": "menu:main"}, "to the disc")
            self.assertEqual(page.locator("#inspector input[data-cmn=label_size]").get_attribute("placeholder"), "18")
            self.assertEqual(errors, [])
            browser.close()

    def test_chapter_menu_look_goes_over_the_discs(self):
        """Use for every title puts the title's look over the disc's: the
        disc's other settings stay; with no look of its own the button is
        greyed and the disc's settings are left alone (§383)."""
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            self.commit(page, "p.disc.chapter_menu = {background_color: '#203040', label_size: 20};"
                              "p.titles[0].auto_chapter_menu = {id: 'chapters', back: 'menu:main'};")
            self.assertTrue(page.locator("#cm-to-disc").is_disabled())
            page.evaluate("document.querySelector('#cm-to-disc').disabled = false")
            page.click("#cm-to-disc")
            page.wait_for_timeout(300)
            self.assertEqual(page.evaluate("S.project.disc.chapter_menu"),
                             {"background_color": "#203040", "label_size": 20})
            self.commit(page, "p.titles[0].auto_chapter_menu = {id: 'chapters', back: 'menu:main', label_size: 18};")
            self.assertFalse(page.locator("#cm-to-disc").is_disabled())
            page.click("#cm-to-disc")
            self.until(page, lambda pr: pr["disc"].get("chapter_menu") == {"background_color": "#203040", "label_size": 18}
                       and pr["titles"][0]["auto_chapter_menu"] == {"id": "chapters", "back": "menu:main"}, "merged")
            self.assertEqual(errors, [])
            browser.close()

    # #244 the theme's and a menu's highlight style
    def test_highlight_default(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=disc]")
            page.locator("#theme-hl").select_option("shape")
            self.until(page, lambda pr: pr["disc"]["theme"]["highlight_style"] == "shape", "theme")
            page.click(".nav-item[data-view=menu][data-id=main]")
            page.locator(".stage .el.button").first.click()
            pick = "#inspector select[data-k=highlight]"
            self.assertEqual(page.input_value(pick), "__none__")
            page.select_option(pick, "underline")
            self.until(page, lambda pr: pr["menus"][0]["buttons"][0].get("highlight") == "underline", "kept")
            page.select_option(pick, "__none__")
            self.until(page, lambda pr: "highlight" not in pr["menus"][0]["buttons"][0], "the menu's")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
