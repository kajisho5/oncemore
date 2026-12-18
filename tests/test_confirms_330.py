"""Confirmations, deletes, silent no-ops and input that silently reverted
(DECISIONS §330–§335; issues #208–#214, #225, #227, #243): a subtitle time
refused keeps what was typed and says why, a cue is deleted after a
question; deleting a title names the links it stops and the playlists it
removes, clearing chapters the links that will play from the start;
manual advance names what it takes; the new-project button says what it
makes; an ID, a page format or a disc label refused says why under the
field; the Layers panel's delete keeps a menu's last button; guards that
did nothing say why; a held menu greys its loop point and fade-out; a build
the server stops answering about is not called failed; several files, or
every unused one, are removed with one question."""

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

SRT = "1\n00:00:05,000 --> 00:00:07,000\nhello\n\n2\n00:00:09,000 --> 00:00:11,000\nworld\n"

# /api/jobs/J1 answers from window.__job, or fails (no status: the server
# not reached) while window.__fail has entries; timers run at once
FAKE_JOB = """() => {
  window.__job = { events: [], next: 0, done: false, ok: null, elapsed: 1, remaining: null };
  window.__fail = [];
  const real = window.api, st = window.setTimeout;
  window.setTimeout = (f, ms, ...a) => st(f, Math.min(ms || 0, 5), ...a);
  window.api = async (url, o) => {
    if (url.startsWith('/api/jobs/J1')) {
      if (window.__fail.length) { window.__fail.shift(); throw new Error('Failed to fetch'); }
      return JSON.parse(JSON.stringify(window.__job));
    }
    return real(url, o);
  };
}"""


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestConfirms330(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-330-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")
        self.decline = False

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def put(self, data):
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)

    def open(self, p, view=".nav-item[data-view=title][data-id=t1]"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors, said = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (said.append((d.type, d.message)),
                                     d.dismiss() if self.decline else d.accept()))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        if view:
            page.click(view, timeout=120000)
        return browser, page, errors, said

    def until(self, page, js, what=None):
        for _ in range(300):
            if page.evaluate(f"() => !!({js})"):
                return
            page.wait_for_timeout(100)
        raise AssertionError(what or js)

    def note(self, page):
        page.locator("#st-paste").wait_for(timeout=5000)
        return page.inner_text("#st-paste")

    def field_err(self, page, sel):
        return page.evaluate(f"""() => {{ const n = document.querySelector({json.dumps(sel)})?.nextElementSibling;
            return n && n.classList.contains('field-err') ? n.textContent : null; }}""")

    # -- #208 -------------------------------------------------------------------
    def test_subtitle_time_kept_and_cue_delete_asked(self):
        with open(os.path.join(self.dir, "media", "a.srt"), "w", encoding="utf-8") as f:
            f.write(SRT)
        data = self.project()
        data["titles"][0]["subtitles"] = [{"file": "media/a.srt"}]
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p)
            page.locator("tr[data-cue='1']").wait_for(timeout=60000)
            end = "tr[data-cue='0'] [data-f=end]"
            page.fill(end, "00:00:01")
            page.press(end, "Tab")
            self.until(page, f"document.querySelector({json.dumps(end)}).nextElementSibling?.classList.contains('field-err')",
                       "no reason under the field")
            self.assertEqual(page.input_value(end), "00:00:01")          # (what was typed stays)
            self.assertIn("Subtitle 1", self.field_err(page, end))
            self.assertEqual(said, [])
            with open(os.path.join(self.dir, "media", "a.srt"), encoding="utf-8") as f:
                self.assertEqual(f.read(), SRT)                           # (not saved)
            # deleting a cue asks first: declined, nothing changes
            page.fill(end, "00:00:07")
            page.press(end, "Tab")
            page.wait_for_timeout(500)
            self.decline = True
            page.click("[data-delcue='0']")
            self.until(page, "true")
            page.wait_for_timeout(300)
            self.assertEqual(len(said), 1)
            self.assertEqual(said[0][0], "confirm")
            self.assertIn("hello", said[0][1])
            self.assertIn("Undo does not", said[0][1])
            self.assertEqual(page.locator("tr[data-cue]").count(), 2)
            self.decline = False
            page.click("[data-delcue='0']")
            page.locator("tr[data-cue='1']").wait_for(state="detached")
            with open(os.path.join(self.dir, "media", "a.srt"), encoding="utf-8") as f:
                self.assertNotIn("hello", f.read())
            self.assertEqual(errors, [])
            browser.close()

    # -- #209 -------------------------------------------------------------------
    def test_delete_and_clear_name_what_they_change(self):
        data = self.project()
        data["playlists"] = [{"id": "pl", "items": ["t2"]}]
        data["menus"][0]["buttons"].append({"id": "c2", "label": "CHAPTER 2", "x": 400, "y": 220,
                                            "action": "chapter:t1:2"})
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p)
            self.decline = True
            page.click(".nav-item[data-view=title][data-id=t2]")
            page.click("#trash")
            self.until(page, "true")
            page.wait_for_timeout(300)
            kind, msg = said[-1]
            self.assertEqual(kind, "confirm")
            self.assertIn("will stop instead", msg)
            self.assertIn("button “SAMPLE TITLE B” of menu “main”", msg)
            self.assertIn("left empty and are removed: playlist “pl”", msg)
            self.assertEqual([t["id"] for t in self.project()["titles"]], ["t1", "t2"])
            # clearing t1's chapters: the link to chapter 2 will play t1 from its start
            page.click(".nav-item[data-view=title][data-id=t1]")
            page.evaluate("runCommand('clear_chapters')")
            page.wait_for_timeout(300)
            kind, msg = said[-1]
            self.assertIn("from its start", msg)
            self.assertIn("button “CHAPTER 2” of menu “main”", msg)
            self.assertEqual(page.evaluate("S.project.menus[0].buttons[3].action"), "chapter:t1:2")
            self.decline = False
            page.evaluate("runCommand('clear_chapters')")
            self.until(page, "S.project.menus[0].buttons[3].action === 'title:t1'", "chapters not cleared")
            self.assertEqual(errors, [])
            browser.close()

    # -- #210 -------------------------------------------------------------------
    def test_manual_advance_names_what_goes(self):
        data = self.project()
        data["titles"].append({"id": "ss", "slideshow": {
            "slides": [{"image": "media/menu_bg.png", "duration": 3, "transition": "fade"},
                       {"image": "media/menu_bg.png"}], "transition": "fade"}})
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p, ".nav-item[data-view=title][data-id=ss]")
            page.locator("#ss-manual").wait_for()
            self.decline = True
            page.click("#ss-manual")
            page.wait_for_timeout(300)
            self.assertEqual(said[-1][0], "confirm")
            self.assertIn("transitions", said[-1][1])
            self.assertIn("each picture's seconds", said[-1][1])
            self.assertFalse(page.is_checked("#ss-manual"))
            self.assertNotIn("advance", page.evaluate("S.project.titles[2].slideshow"))
            self.decline = False
            page.click("#ss-manual")
            self.until(page, "S.project.titles[2].slideshow.advance === 'manual'", "not manual")
            page.evaluate("undo()")             # (Undo brings them back)
            self.assertEqual(page.evaluate("S.project.titles[2].slideshow.transition"), "fade")
            self.assertEqual(errors, [])
            browser.close()

    def test_manual_advance_names_a_slides_own_pan_zoom(self):
        """A slide's own pan & zoom goes too when Advance by hand is ticked,
        so the question names it, even with none on the slideshow (§384)."""
        data = self.project()
        data["titles"].append({"id": "ss", "slideshow": {
            "slides": [{"image": "media/menu_bg.png", "pan_zoom": True},
                       {"image": "media/menu_bg.png"}]}})
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p, ".nav-item[data-view=title][data-id=ss]")
            page.locator("#ss-manual").wait_for()
            self.decline = True
            page.click("#ss-manual")
            page.wait_for_timeout(300)
            self.assertTrue(said, "nothing asked")
            self.assertEqual(said[-1][0], "confirm")
            self.assertIn("pan and zoom", said[-1][1])
            self.assertFalse(page.is_checked("#ss-manual"))
            self.assertTrue(page.evaluate("S.project.titles[2].slideshow.slides[0].pan_zoom"))
            self.assertEqual(errors, [])
            browser.close()

    # -- #211 -------------------------------------------------------------------
    def test_new_project_button_names_what_it_makes(self):
        d = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-330-new-"))
        self.addCleanup(shutil.rmtree, d, True)
        s = GuiServer(d)
        self.addCleanup(s.close)
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            for locale, text in (("en-US", "Create empty project"), ("ja-JP", "空のプロジェクトを作成")):
                page = browser.new_page(locale=locale)
                page.goto(f"{s.base}/#token={s.app.token}")
                page.locator("#np-empty").wait_for(timeout=60000)
                self.assertEqual(page.inner_text("#np-empty").strip(), text)
                page.close()
            browser.close()

    # -- #212 -------------------------------------------------------------------
    def test_refused_ids_and_label_say_why(self):
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            page.locator("#menu-id").wait_for()
            for typed, why in (("メイン", "only the letters"), ("", "cannot be empty"), ("a" * 101, "up to 100")):
                page.fill("#menu-id", typed)
                page.press("#menu-id", "Enter")
                self.until(page, "document.querySelector('#menu-id').nextElementSibling?.classList.contains('field-err')")
                self.assertEqual(page.input_value("#menu-id"), "main")
                self.assertIn(why, self.field_err(page, "#menu-id"))
            # a title's id already used
            page.click(".nav-item[data-view=title][data-id=t1]")
            page.locator("#ti-id").wait_for()
            page.fill("#ti-id", "t2")
            page.press("#ti-id", "Enter")
            self.until(page, "document.querySelector('#ti-id').nextElementSibling?.classList.contains('field-err')")
            self.assertIn("already used", self.field_err(page, "#ti-id"))
            self.assertEqual(page.input_value("#ti-id"), "t1")
            # Rename: the character said, never put in as _
            page.evaluate("renameBox()")
            page.fill("#rn-id", "my title")
            page.click("#rn-ok")
            self.assertIn("only the letters", page.inner_text("#rn-err"))
            self.assertIn("my_title", page.inner_text("#rn-err"))
            self.assertEqual(page.evaluate("S.project.titles[0].id"), "t1")
            page.keyboard.press("Escape")
            # the disc's label emptied: kept, and said
            page.evaluate("select('disc')")
            lab = "#inspector input[data-k=label]"
            page.locator(lab).wait_for()
            page.fill(lab, " ")
            page.press(lab, "Tab")
            self.until(page, f"document.querySelector({json.dumps(lab)}).nextElementSibling?.classList.contains('field-err')")
            self.assertEqual(page.input_value(lab), "SAMPLE_DISC")
            self.assertIn("cannot be empty", self.field_err(page, lab))
            self.assertEqual(self.project()["disc"]["label"], "SAMPLE_DISC")
            self.assertEqual(said, [])
            self.assertEqual(errors, [])
            browser.close()

    # -- #213, #214 -------------------------------------------------------------
    def test_last_button_kept_and_guards_say_why(self):
        data = self.project()
        data["menus"][0]["buttons"] = data["menus"][0]["buttons"][:1]
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            row = "#layers .layer-row[data-lk=button][data-li='0'] [data-ldel]"
            page.locator(row).wait_for(state="attached")
            page.eval_on_selector(row, "b => b.click()")      # (✕ shows on hover)
            self.assertIn("at least one button", self.note(page))
            self.assertEqual(len(page.evaluate("S.project.menus[0].buttons")), 1)
            # the Layers ✕ on a text: gone, and the way back said
            page.evaluate("S.pasteNote = null; renderStatus()")
            page.eval_on_selector("#layers .layer-row[data-lk=text][data-li='0'] [data-ldel]", "b => b.click()")
            self.assertIn("Undo", self.note(page))
            self.assertEqual(page.evaluate("S.project.menus[0].texts || []"), [])
            # Delete with the last button selected
            page.evaluate("S.pasteNote = null; S.element = {kind: 'button', i: 0}; S.sels = [S.element]; renderStatus()")
            page.evaluate("deleteElements()")
            self.assertIn("at least one button", self.note(page))
            self.assertEqual(len(page.evaluate("S.project.menus[0].buttons")), 1)
            # Delete Page: what went and the way back
            page.evaluate("S.pasteNote = null; S.element = null; S.sels = []; addPage()")
            self.until(page, "S.project.menus[0].pages === 2")
            page.evaluate("runCommand('delete_page')")
            self.assertIn("Deleted page 2", self.note(page))
            # the Delete key on a title
            page.click(".nav-item[data-view=title][data-id=t1]")
            page.locator("#add-ch").wait_for()
            page.evaluate("S.pasteNote = null; document.activeElement.blur(); runCommand('delete', 'key')")
            self.assertIn("Edit > Delete", self.note(page))
            self.assertEqual(len(self.project()["titles"]), 2)
            # a chapter at the playhead where one is (0 s)
            page.evaluate("S.pasteNote = null")
            page.click("#add-ch")
            self.assertIn("half a second", self.note(page))
            # Save As with no name
            page.evaluate("runCommand('save_as')")
            page.locator("#fb-name").wait_for()
            page.fill("#fb-name", "")
            page.click("#fb-ok")
            self.assertEqual(page.inner_text("#fb-err"), "Type a name first.")
            self.assertEqual(said, [])
            self.assertEqual(errors, [])
            browser.close()

    # -- 1.6.19: OK pressed while the folder list is still coming ------------------
    def test_save_as_error_kept_when_the_folders_come_late(self):
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p)
            # the folder list held until the test lets it come
            page.evaluate("""() => { const real = window.api; window.api = (url, o) =>
                url.startsWith('/api/dirs')
                  ? new Promise((ok, no) => { window.__dirs = () => real(url, o).then(ok, no); })
                  : real(url, o); }""")
            page.evaluate("runCommand('save_as')")
            page.locator("#fb-name").wait_for()
            self.until(page, "!!window.__dirs")
            page.fill("#fb-name", "")
            page.click("#fb-ok")
            self.assertEqual(page.inner_text("#fb-err"), "Type a name first.")
            page.evaluate("window.__dirs()")
            self.until(page, "document.querySelector('#fb-list [data-dir], #fb-list .hint')")
            self.assertEqual(page.inner_text("#fb-err"), "Type a name first.")
            self.assertEqual(said, [])
            self.assertEqual(errors, [])
            browser.close()

    # -- #225 -------------------------------------------------------------------
    def test_still_menu_greys_loop_point_and_fade_out(self):
        data = self.project()
        data["menus"][0]["still"] = True
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            lp, fo = "#inspector input[data-k=loop_point]", "#inspector input[data-k=fade_out]"
            page.locator(lp).wait_for()
            self.assertTrue(page.is_disabled(lp))
            self.assertTrue(page.is_disabled(fo))
            self.assertIn("holds its picture", page.get_attribute(lp, "title"))
            self.assertEqual(page.locator("#still-clash").count(), 0)
            # a value already there: open to be cleared, and the clash said
            page.evaluate("commit((p) => { p.menus[0].fade_out = 2; })")
            page.locator("#still-clash").wait_for()
            self.assertFalse(page.is_disabled(fo))
            self.assertTrue(page.is_disabled(lp))
            self.assertIn("“Fade out at the end (s)”", page.inner_text("#still-clash"))
            # not held: both open
            page.uncheck("#inspector input[data-k=still]")
            self.until(page, "!S.project.menus[0].still")
            page.locator(lp).wait_for()
            self.assertFalse(page.is_disabled(lp))
            self.assertEqual(page.locator("#still-clash").count(), 0)
            self.assertEqual(errors, [])
            browser.close()

    # -- #227 -------------------------------------------------------------------
    def test_build_out_of_reach_is_not_failed(self):
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p)
            page.evaluate(FAKE_JOB)
            page.evaluate("window.__fail = Array(100000).fill(1)")
            page.evaluate("S.leftTab = 'build'; renderSidebar(); S.job = {id: 'J1', done: false}; S.jobEvents = []; S.jobNext = 0; pollJob()")
            self.until(page, "S.job.lost", "never said out of reach")
            self.assertFalse(page.evaluate("S.job.done"))
            page.locator("#job-lost").wait_for()
            self.assertIn("may still be running", page.inner_text("#job-lost"))
            self.assertEqual(page.locator("#build-error").count(), 0)
            # the server answers again: picked up, and the build ends as it does
            page.evaluate("window.__fail = []; window.__job.done = true; window.__job.ok = true")
            self.until(page, "S.job.done && S.job.ok && !S.job.lost", "not picked up again")
            page.locator("#job-lost").wait_for(state="detached")
            self.assertEqual(errors, [])
            browser.close()

    # -- #243 -------------------------------------------------------------------
    def test_remove_several_files_and_every_unused_one(self):
        media = os.path.join(self.dir, "media")
        for name in ("extra.png", "spare.png", "more.png"):
            shutil.copy(os.path.join(media, "menu_bg.png"), os.path.join(media, name))
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p)
            mod = "Meta" if page.evaluate("IS_MAC") else "Control"
            page.click(".media-item[data-media='media/extra.png']")
            page.click(".media-item[data-media='media/spare.png']", modifiers=[mod])
            page.click(".media-item[data-media='media/menu_bg.png']", modifiers=[mod])
            page.click("#trash")
            self.until(page, "!S.media.some((m) => m.path === 'media/spare.png')", "not removed")
            self.assertEqual(len(said), 1)                        # (one question)
            kind, msg = said[0]
            self.assertEqual(kind, "confirm")
            self.assertIn("these 2 files", msg)
            self.assertIn("used in the project and stay: menu_bg.png", msg)
            for name in ("extra.png", "spare.png"):
                self.assertTrue(os.path.isfile(os.path.join(self.dir, "removed", name)))
            self.assertTrue(os.path.isfile(os.path.join(media, "menu_bg.png")))
            # File > Remove unused files
            self.assertTrue(page.evaluate("COMMANDS.remove_unused.when()"))
            page.evaluate("runCommand('remove_unused')")
            self.until(page, "!S.media.some((m) => m.path === 'media/more.png')", "unused not removed")
            self.assertTrue(os.path.isfile(os.path.join(self.dir, "removed", "more.png")))
            self.assertTrue(os.path.isfile(os.path.join(media, "menu_bg.png")))
            self.assertFalse(page.evaluate("COMMANDS.remove_unused.when()"))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
