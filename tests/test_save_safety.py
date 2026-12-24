"""The person's work is not lost or overwritten without a word (DECISIONS
§192): a project that cannot be opened leaves the app on the one it has; a
save says which project and which revision it is for and is refused
otherwise; a failed save is said until one succeeds and stops Build and
Check; what is not saved goes out as the page closes; a link in media/ to a
file that is gone does not stop the project opening; the subtitle editor
keeps the file as it was before it first rewrites it."""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from oncemore.gui.server import App

from .test_gui import GuiServer, _chromium

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

PJ = "project.oncemore.json"
SRT = ("1\n00:00:01,000 --> 00:00:02,000\n<i>Hello</i>\n\n"
       "NOTE kept by the person\n\n"
       "7\n00:00:03,000 --> 00:00:04,000\nWorld\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-safe-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.dir = os.path.join(self.root, "one")
        self.other = os.path.join(self.root, "two")
        os.makedirs(self.dir)
        os.makedirs(self.other)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        code, r = self.s.call("/api/new", "POST", {"label": "ONE"})
        self.assertEqual(code, 200, r)

    def file(self, directory=None):
        return os.path.join(directory or self.dir, PJ)

    def text(self, directory=None):
        with open(self.file(directory), encoding="utf-8") as f:
            return f.read()

    def project(self, directory=None):
        return json.loads(self.text(directory))

    def backup_labels(self):
        out = []
        backups = os.path.join(self.dir, ".oncemore-backup")
        for n in os.listdir(backups):
            with open(os.path.join(backups, n), encoding="utf-8") as f:
                out.append(json.load(f)["disc"]["label"])
        return out

    def state(self):
        code, r = self.s.call("/api/state")
        self.assertEqual(code, 200, r)
        return r

    def put(self, project, **more):
        return self.s.call("/api/project", "PUT", dict({"project": project}, **more))

    def make_other(self, label="TWO"):
        data = self.project()
        data["disc"]["label"] = label
        with open(self.file(self.other), "w", encoding="utf-8") as f:
            json.dump(data, f)
        return data


class TestSwitchAllOrNothing(Base):
    def test_a_project_that_cannot_be_read_is_not_opened(self):
        with open(self.file(self.other), "w", encoding="utf-8") as f:
            f.write('{"version": 1, "disc": {')            # (cut short: not JSON)
        broken = self.text(self.other)
        code, r = self.s.call("/api/switch", "POST", {"path": self.other})
        self.assertEqual(code, 422, r)
        self.assertEqual(r["code"], "bad_json")
        # the app is still on the first project, as the page is
        self.assertEqual(self.s.app.dir, self.dir)
        st = self.state()
        self.assertEqual((st["dir"], st["project"]["disc"]["label"]), (self.dir, "ONE"))
        # ... so the page's next save goes to the first project's file
        data = st["project"]
        data["disc"]["label"] = "EDITED"
        code, r = self.put(data, dir=st["dir"], rev=st["rev"])
        self.assertEqual(code, 200, r)
        self.assertEqual(self.project()["disc"]["label"], "EDITED")
        self.assertEqual(self.text(self.other), broken)

    def test_a_good_project_is_opened(self):
        self.make_other()
        code, r = self.s.call("/api/switch", "POST", {"path": self.other})
        self.assertEqual(code, 200, r)
        self.assertEqual((r["dir"], r["project"]["disc"]["label"]), (self.other, "TWO"))
        self.assertEqual(self.s.app.dir, self.other)
        self.assertEqual(self.state()["rev"], r["rev"])

    def test_save_as_moves_only_when_the_copy_is_written(self):
        dest = os.path.join(self.root, "copy")
        with mock.patch.object(App, "save", side_effect=OSError(28, "No space left on device")):
            code, r = self.s.call("/api/save_as", "POST",
                                  {"path": dest, "project": self.project()})
        self.assertEqual(code, 500, r)
        self.assertEqual(self.s.app.dir, self.dir)
        self.assertFalse(os.path.exists(dest))              # (nothing half-made is left: §552)
        data = self.project()
        data["disc"]["label"] = "COPY"
        code, r = self.s.call("/api/save_as", "POST", {"path": dest, "project": data})
        self.assertEqual(code, 200, r)
        self.assertEqual((r["dir"], self.project(dest)["disc"]["label"]), (dest, "COPY"))
        self.assertEqual(self.project()["disc"]["label"], "ONE")


class TestSaveIdentity(Base):
    def test_state_gives_a_revision_and_a_save_returns_the_next(self):
        st = self.state()
        self.assertTrue(st["rev"])
        data = st["project"]
        data["disc"]["label"] = "A"
        code, r = self.put(data, dir=st["dir"], rev=st["rev"])
        self.assertEqual(code, 200, r)
        self.assertNotEqual(r["rev"], st["rev"])
        self.assertEqual(r["rev"], self.state()["rev"])
        # the next save from the same page carries the revision returned
        data["disc"]["label"] = "B"
        code, r2 = self.put(data, dir=st["dir"], rev=r["rev"])
        self.assertEqual(code, 200, r2)
        self.assertEqual(self.project()["disc"]["label"], "B")

    def test_a_save_for_another_project_is_refused(self):
        self.make_other()
        st = self.state()
        code, r = self.s.call("/api/switch", "POST", {"path": self.other})
        self.assertEqual(code, 200, r)
        before = self.text(self.other)
        # the page that still shows the first project saves
        code, r = self.put(st["project"], dir=st["dir"], rev=st["rev"])
        self.assertEqual(code, 409, r)
        self.assertEqual(r["code"], "save_other_project")
        self.assertEqual(self.text(self.other), before)

    def test_a_folder_that_moved_is_said_as_that(self):
        st = self.state()
        moved = st["dir"] + "-moved"
        os.rename(st["dir"], moved)
        try:
            for body in ({"rev": st["rev"]}, {"force": True}):
                code, r = self.put(st["project"], dir=st["dir"], **body)
                self.assertEqual((code, r["code"]), (409, "project_gone"))
                self.assertEqual(r["params"], {"dir": st["dir"]})
                self.assertFalse(os.path.exists(st["dir"]))
        finally:
            os.rename(moved, st["dir"])
        self.assertEqual(self.put(st["project"], dir=st["dir"], rev=st["rev"])[0], 200)

    def test_a_save_from_an_older_revision_is_refused(self):
        st = self.state()
        a = json.loads(json.dumps(st["project"]))
        a["disc"]["label"] = "FROM_A"
        self.assertEqual(self.put(a, dir=st["dir"], rev=st["rev"])[0], 200)
        b = json.loads(json.dumps(st["project"]))
        b["disc"]["target"] = "DVD9"
        code, r = self.put(b, dir=st["dir"], rev=st["rev"])      # (the second window)
        self.assertEqual(code, 409, r)
        self.assertEqual(r["code"], "save_conflict")
        on_disk = self.project()
        self.assertEqual((on_disk["disc"]["label"], on_disk["disc"]["target"]), ("FROM_A", "DVD5"))
        # the person chose this window's version: written, the other kept as a backup
        code, r = self.put(b, dir=st["dir"], force=True)
        self.assertEqual(code, 200, r)
        self.assertEqual(self.project()["disc"]["target"], "DVD9")
        self.assertIn("FROM_A", self.backup_labels())

    def test_a_change_by_the_command_line_is_a_new_revision(self):
        st = self.state()
        # (the command line, an agent or a text editor writes the file itself)
        data = self.project()
        data["disc"]["label"] = "BY_CLI"
        with open(self.file(), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        self.assertNotEqual(self.state()["rev"], st["rev"])
        mine = st["project"]
        mine["disc"]["target"] = "DVD9"
        code, r = self.put(mine, dir=st["dir"], rev=st["rev"])
        self.assertEqual((code, r.get("code")), (409, "save_conflict"))
        self.assertEqual(self.project()["disc"]["label"], "BY_CLI")

    def test_a_save_without_identity_is_written_as_before(self):
        data = self.project()
        data["disc"]["label"] = "PLAIN"
        code, r = self.put(data)
        self.assertEqual(code, 200, r)
        self.assertEqual(self.project()["disc"]["label"], "PLAIN")
        self.assertEqual(r["rev"], self.state()["rev"])

    def test_the_last_save_of_a_closing_page_follows_the_one_under_way(self):
        st = self.state()
        one = json.loads(json.dumps(st["project"]))
        one["disc"]["label"] = "FIRST"
        two = json.loads(json.dumps(one))
        two["disc"]["label"] = "SECOND"
        # in order: the second names the first, whose answer the page never read
        self.assertEqual(self.put(one, dir=st["dir"], rev=st["rev"], tag="t1")[0], 200)
        code, r = self.put(two, dir=st["dir"], rev=st["rev"], tag="t2", follows="t1")
        self.assertEqual(code, 200, r)
        self.assertEqual(self.project()["disc"]["label"], "SECOND")
        # out of order: the older one, arriving last, is refused
        st = self.state()
        self.assertEqual(self.put(one, dir=st["dir"], rev=st["rev"], tag="t4", follows="t3")[0], 200)
        code, r = self.put(two, dir=st["dir"], rev=st["rev"], tag="t3")
        self.assertEqual((code, r.get("code")), (409, "save_conflict"))
        # and it follows only the save written last
        code, r = self.put(two, dir=st["dir"], rev=st["rev"], tag="t5", follows="t1")
        self.assertEqual(code, 409, r)

    def test_each_save_writes_through_a_file_of_its_own(self):
        # (what stopped every save before: something in the way at the one
        # temporary name all saves shared)
        os.mkdir(self.file() + ".tmp")
        st = self.state()
        data = st["project"]
        data["disc"]["label"] = "THROUGH"
        code, r = self.put(data, dir=st["dir"], rev=st["rev"])
        self.assertEqual(code, 200, r)
        self.assertEqual(self.project()["disc"]["label"], "THROUGH")
        os.rmdir(self.file() + ".tmp")
        self.assertEqual([n for n in os.listdir(self.dir) if n.endswith(".tmp")], [])

    def test_saves_at_once_leave_one_whole_file(self):
        data = self.project()
        codes = []

        def write(i):
            d = json.loads(json.dumps(data))
            d["disc"]["label"] = f"W{i}"
            d["titles"] = [{"id": f"t{n}", "source": "media/x.mp4", "name": "x" * 200}
                           for n in range(40)]
            codes.append(self.put(d)[0])

        threads = [threading.Thread(target=write, args=(i,)) for i in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(codes, [200] * 12)
        self.assertRegex(self.project()["disc"]["label"], r"^W\d+$")
        self.assertEqual([n for n in os.listdir(self.dir) if n.endswith(".tmp")], [])

    def test_a_disk_that_refuses_is_an_answer_with_a_code(self):
        st = self.state()
        with mock.patch("oncemore.gui.server.os.replace",
                        side_effect=OSError(28, "No space left on device")):
            code, r = self.put(st["project"], dir=st["dir"], rev=st["rev"])
        self.assertEqual(code, 500, r)
        self.assertEqual(r["code"], "io_error")
        self.assertIn("No space left", r["error"])
        self.assertEqual([n for n in os.listdir(self.dir) if n.endswith(".tmp")], [])
        self.assertEqual(self.state()["rev"], st["rev"])


class TestDanglingLink(Base):
    def test_a_link_to_a_file_that_is_gone_is_left_out(self):
        media = os.path.join(self.dir, "media")
        with open(os.path.join(media, "real.srt"), "w", encoding="utf-8") as f:
            f.write(SRT)
        try:
            os.symlink(os.path.join(self.root, "not-connected", "show.mp4"),
                       os.path.join(media, "show.mp4"))
        except (OSError, NotImplementedError):
            self.skipTest("no symbolic links here")
        data = self.project()
        data["titles"] = [{"id": "t1", "source": "media/show.mp4"}]
        code, r = self.put(data)
        self.assertEqual(code, 200, r)
        st = self.state()                                  # (was: no answer at all)
        self.assertEqual([m["path"] for m in st["media"]], ["media/real.srt"])
        # its use is an issue like any missing file's
        self.assertIn("titles[0].source", [i["path"] for i in st["check"]["issues"]])
        # and the project opens from elsewhere
        self.make_other()
        self.assertEqual(self.s.call("/api/switch", "POST", {"path": self.other})[0], 200)
        code, r = self.s.call("/api/switch", "POST", {"path": self.dir})
        self.assertEqual(code, 200, r)
        self.assertEqual(r["project"]["titles"][0]["source"], "media/show.mp4")


class TestSubtitleBackup(Base):
    def setUp(self):
        super().setUp()
        self.srt = os.path.join(self.dir, "media", "talk.srt")
        with open(self.srt, "w", encoding="utf-8") as f:
            f.write(SRT)

    def write(self, text, path="media/talk.srt"):
        return self.s.call("/api/subtitles?path=" + path, "PUT",
                           {"cues": [{"start": 1, "end": 2, "text": text}]})

    def read(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_the_first_rewrite_keeps_the_file_as_it_was(self):
        code, r = self.write("Hello there")
        self.assertEqual(code, 200, r)
        self.assertEqual(r["backup"], "media/talk.srt.bak")
        self.assertEqual(self.read(self.srt + ".bak"), SRT)
        self.assertIn("Hello there", self.read(self.srt))
        # later rewrites in the session leave the copy alone
        code, r = self.write("Hello again")
        self.assertEqual(code, 200, r)
        self.assertNotIn("backup", r)
        self.assertEqual(self.read(self.srt + ".bak"), SRT)
        # the copy is not a subtitle file of the project
        self.assertEqual([m["path"] for m in r["media"]], ["media/talk.srt"])

    def test_a_copy_already_there_is_never_replaced(self):
        with open(self.srt + ".bak", "w", encoding="utf-8") as f:
            f.write("the person's own copy\n")
        code, r = self.write("Hello there")
        self.assertEqual(code, 200, r)
        self.assertNotIn("backup", r)
        self.assertEqual(self.read(self.srt + ".bak"), "the person's own copy\n")

    def test_a_file_the_editor_made_has_no_copy(self):
        code, r = self.write("New", path="media/new.srt")
        self.assertEqual(code, 200, r)
        code, r = self.write("New again", path="media/new.srt")
        self.assertEqual(code, 200, r)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "media", "new.srt.bak")))
        self.assertEqual([n for n in os.listdir(os.path.join(self.dir, "media"))
                          if n.endswith(".tmp")], [])


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
class TestSavingInThePage(Base):
    def launch(self, p, full=False):
        # (full: the browser itself, not Playwright's headless shell, which
        # drops a request sent as its page closes; DECISIONS 194)
        if full:
            try:
                return p.chromium.launch(channel="chromium")
            except Exception:
                pass
        try:
            return p.chromium.launch()
        except Exception:
            exe = _chromium()
            if not exe:
                self.skipTest("no Chromium for Playwright")
            return p.chromium.launch(executable_path=exe)

    def open(self, browser, locale="en-US"):
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        page.dialogs, page.errors = [], []
        page.on("dialog", lambda d: (page.dialogs.append(d.message), d.accept()))
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.wait_for_function("() => S.project && S.version && S.recent")
        return page

    def edit(self, page, label):
        page.evaluate("(v) => commit((p) => { p.disc.label = v; })", label)

    def wait_label(self, label, directory=None, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.project(directory)["disc"]["label"] == label:
                    return
            except ValueError:
                pass
            time.sleep(0.05)
        self.fail(f"{label} not saved: {self.text(directory)[:200]}")

    def test_a_failed_open_leaves_the_page_and_the_app_on_the_same_project(self):
        with open(self.file(self.other), "w", encoding="utf-8") as f:
            f.write("{ not a project")
        with sync_playwright() as p:
            browser = self.launch(p)
            page = self.open(browser)
            # (File > Open recent on a folder whose project file was cut short)
            page.evaluate("""async (path) => {
              S.recent = [{ path }];
              await openRecent(S.recent[0]); }""", self.other)
            self.assertEqual(len(page.dialogs), 1, page.dialogs)      # (said)
            self.assertEqual(page.evaluate("() => S.dir"), self.dir)
            self.edit(page, "STILL_ONE")
            self.wait_label("STILL_ONE")
            self.assertEqual(self.text(self.other), "{ not a project")
            self.assertTrue(page.locator("#save-banner").is_hidden())
            self.assertEqual(page.errors, [])
            browser.close()

    def test_a_second_window_does_not_overwrite_and_offers_to_reload(self):
        for locale, words in (("en-US", "changed elsewhere"), ("ja-JP", "ほかの場所")):
            with self.subTest(locale=locale), sync_playwright() as p:
                fresh = self.project()
                fresh["disc"].update(label="ONE", target="DVD5")
                self.assertEqual(self.put(fresh)[0], 200)
                browser = self.launch(p)
                a, b = self.open(browser, locale), self.open(browser, locale)
                self.edit(a, "FROM_A")
                self.wait_label("FROM_A")
                b.evaluate("() => commit((p) => { p.disc.target = 'DVD9'; })")
                banner = b.locator("#save-banner")
                banner.wait_for(state="visible")
                self.assertIn(words, banner.inner_text())
                on_disk = self.project()
                self.assertEqual((on_disk["disc"]["label"], on_disk["disc"]["target"]),
                                 ("FROM_A", "DVD5"))
                # it stays, and nothing is saved over the other window's work
                self.edit(b, "FROM_B")
                b.wait_for_timeout(1200)
                self.assertTrue(banner.is_visible())
                self.assertEqual(self.project()["disc"]["label"], "FROM_A")
                # Build does not start on the file the page does not show
                asked = []
                b.on("request", lambda r: asked.append(r.url))
                b.evaluate("() => startBuild()")
                self.assertTrue(b.dialogs, "nothing said")
                self.assertFalse([u for u in asked if u.endswith("/api/build")], asked)
                # Reload: the project as it is on disk; this window's one Undo away
                b.click("#save-reload")
                banner.wait_for(state="hidden")
                self.assertEqual(b.evaluate("() => S.project.disc.label"), "FROM_A")
                b.evaluate("() => undo()")
                self.wait_label("FROM_B")
                self.assertEqual(self.project()["disc"]["target"], "DVD9")
                self.assertTrue(banner.is_hidden())
                self.assertEqual(a.errors + b.errors, [])
                browser.close()

    def test_this_windows_version_can_be_saved_over(self):
        with sync_playwright() as p:
            browser = self.launch(p)
            a, b = self.open(browser), self.open(browser)
            self.edit(a, "FROM_A")
            self.wait_label("FROM_A")
            self.edit(b, "FROM_B")
            b.locator("#save-mine").click()
            self.wait_label("FROM_B")
            b.locator("#save-banner").wait_for(state="hidden")
            self.assertIn("FROM_A", self.backup_labels())
            browser.close()

    def test_a_failed_save_is_said_until_one_succeeds_and_stops_build_and_check(self):
        with sync_playwright() as p:
            browser = self.launch(p)
            page = self.open(browser)
            asked = []
            page.on("request", lambda r: asked.append(r.url.rsplit("/api/", 1)[-1]))
            banner = page.locator("#save-banner")
            self.assertTrue(banner.is_hidden())
            failing = mock.patch("oncemore.gui.server.os.replace",
                                 side_effect=OSError(28, "No space left on device"))
            failing.start()
            try:
                self.edit(page, "NOT_ON_DISK")
                banner.wait_for(state="visible")
                self.assertIn("could not be saved", banner.inner_text())
                self.assertIn("No space left", banner.inner_text())
                self.assertIn("*", page.title())
                # Build and Check stop, saying why; nothing runs on the older file
                for start in ("startBuild", "runCheck"):
                    del page.dialogs[:], asked[:]
                    page.evaluate(f"() => {start}()")
                    self.assertEqual(len(page.dialogs), 1, (start, page.dialogs))
                    self.assertIn("could not be saved", page.dialogs[0])
                    self.assertEqual([u for u in asked if u in ("build", "validate")], [], start)
                self.assertFalse(page.evaluate("() => window.oncemoreFlush()"))
                self.assertTrue(banner.is_visible())
            finally:
                failing.stop()
            self.assertEqual(self.project()["disc"]["label"], "ONE")
            page.click("#save-retry")
            banner.wait_for(state="hidden")
            self.assertEqual(self.project()["disc"]["label"], "NOT_ON_DISK")
            self.assertNotIn("*", page.title())
            self.assertEqual(page.errors, [])
            browser.close()

    def test_an_edit_is_saved_when_the_window_closes_at_once(self):
        with sync_playwright() as p:
            browser = self.launch(p, full=True)
            page = self.open(browser)
            self.edit(page, "LAST_EDIT")
            page.close(run_before_unload=True)          # (well inside the half second)
            # (the request outlives the page)
            self.wait_label("LAST_EDIT", timeout=30)
            # ... also while an older save is still on its way
            page = self.open(browser)
            held = threading.Event()
            real = App.check

            def slow(app, data):
                if data["disc"]["label"] == "EARLIER":
                    held.wait(3)
                return real(app, data)

            with mock.patch.object(App, "check", slow):
                self.edit(page, "EARLIER")
                page.wait_for_function("() => S.saving && S.savingEdits === S.edits")
                self.wait_label("EARLIER")
                self.edit(page, "LATER")
                page.close(run_before_unload=True)
                self.wait_label("LATER", timeout=30)
                held.set()
            browser.close()

    def test_the_wrapper_can_wait_for_the_save(self):
        with sync_playwright() as p:
            browser = self.launch(p)
            page = self.open(browser)
            self.edit(page, "FLUSHED")
            self.assertTrue(page.evaluate("() => window.oncemoreFlush()"))
            self.assertEqual(self.project()["disc"]["label"], "FLUSHED")
            self.assertEqual(page.evaluate("() => S.saveState"), "saved")
            browser.close()

    def test_two_that_wait_for_the_save_send_it_once(self):
        """Build, and what is told beside it, both wait until all is saved: neither sends what the other has just sent
        (they took turns at it, twenty times each, before the build began)."""
        with sync_playwright() as p:
            browser = self.launch(p)
            page = self.open(browser)
            sent = []
            page.on("request", lambda r: sent.append(r.url) if r.method == "PUT" and r.url.endswith("/api/project") else None)
            self.edit(page, "ONCE")
            self.assertEqual(page.evaluate("() => Promise.all([flushSave(), flushSave(), flushSave()])"), [True] * 3)
            self.assertEqual(len(sent), 1)
            self.assertEqual(self.project()["disc"]["label"], "ONCE")
            browser.close()

    def test_an_edit_during_a_save_is_not_called_saved(self):
        self.make_other()
        self.s.call("/api/switch", "POST", {"path": self.other})
        self.s.call("/api/switch", "POST", {"path": self.dir})
        with sync_playwright() as p:
            browser = self.launch(p)
            page = self.open(browser)
            held = threading.Event()
            real = App.check

            def slow(app, data):
                if data["disc"]["label"] == "EDIT_1":
                    held.wait(5)
                return real(app, data)

            with mock.patch.object(App, "check", slow):
                self.edit(page, "EDIT_1")
                page.wait_for_function("() => S.saving")
                page.evaluate("""() => { commit((p) => { p.disc.target = 'DVD9'; });
                                         clearTimeout(S.saveTimer); }""")
                held.set()
                page.wait_for_function("() => !S.saving")
            # the first save is answered: the second edit is still not on disk
            self.assertEqual(page.evaluate("() => S.saveState"), "unsaved")
            self.assertIn("*", page.title())
            # Open recent now saves it first, into its own project
            page.evaluate("""async (path) => {
              await openRecent(S.recent.find((r) => r.path === path)); }""", self.other)
            self.assertEqual(page.evaluate("() => S.dir"), self.other)
            self.assertEqual(self.project()["disc"]["target"], "DVD9")
            page.wait_for_timeout(900)
            self.assertEqual(self.project(self.other)["disc"]["label"], "TWO")
            self.assertEqual(page.errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
