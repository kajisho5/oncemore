"""What a Mac user expects of an app (DECISIONS §187): quitting or closing
during a build asks first, the Mac stays awake while a job runs, a
notification when a long job ends, preferences kept between launches, the
wrapper in Japanese, the engine's own reason on its error page, a project
opened from the Finder, nothing cut off in the smallest window, and the
theme following the Mac's appearance."""

import json
import os
import plistlib
import shutil
import tempfile
import threading
import unittest
from unittest import mock

from oncemore import settings
from oncemore.gui import server

from . import pagekeys
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def swift_func(swift, signature):
    """The text of one Swift function: from its signature to the next one."""
    start = swift.index(signature)
    end = swift.find("\n    func ", start + 1)
    nxt = swift.find("\n    @objc func ", start + 1)
    ends = [e for e in (end, nxt) if e > 0]
    return swift[start:min(ends) if ends else len(swift)]


class TestMacWrapper(unittest.TestCase):
    """macos/Oncemore/main.swift, Info.plist and build_app.sh (no Swift
    toolchain here: the macos-app CI job compiles them)."""

    def setUp(self):
        self.swift = read("macos", "Oncemore", "main.swift")
        self.plist = plistlib.loads(read("macos", "Info.plist").replace("@VERSION@", "0")
                                    .replace("@BUILD@", "0").encode())

    def test_quit_close_and_open_ask_while_a_job_runs(self):
        s = self.swift
        self.assertIn("NSWindowDelegate", s)
        self.assertIn("window.delegate = self", s)
        self.assertIn('add(self, name: "oncemoreBusy")', s)
        quit_ = swift_func(s, "func applicationShouldTerminate(_ sender: NSApplication)")
        self.assertIn("return .terminateLater", quit_)
        self.assertIn("NSApp.reply(toApplicationShouldTerminate: ok)", quit_)
        # (quit and close go through confirmLeave, which asks while a job
        # runs and then waits for the page's save: §199)
        self.assertIn("confirmLeave(quit: true)", quit_)
        leave = swift_func(s, "func confirmLeave(quit: Bool")
        self.assertIn("busyText == nil", leave)
        self.assertIn("confirmStop(quit: quit)", leave)
        close = swift_func(s, "func windowShouldClose(_ sender: NSWindow) -> Bool")
        self.assertIn("return false", close)
        self.assertIn("confirmLeave(quit: true)", close)
        ask = swift_func(s, "func confirmStop(quit: Bool")
        self.assertIn('"A build is running. Quit and stop it?"', ask)
        self.assertIn('"ビルド中です。終了して中止しますか？"', ask)
        # Cancel first: the default button (Return)
        self.assertLess(ask.index('"キャンセル" : "Cancel"'), ask.index('"終了" : "Quit"'))
        self.assertIn("beginSheetModal", ask)
        for name in ("@objc func openProject(", "@objc func newProject("):
            self.assertIn("confirmLeave(quit: false)", swift_func(s, name), name)
        self.assertIn("confirmLeave(quit: false)",
                      swift_func(s, "func application(_ application: NSApplication, open urls: [URL])"))

    def test_a_new_project_of_a_name_that_is_there(self):
        """The project of that name is not opened as if it were the new one (§510)."""
        new = swift_func(self.swift, "func nameNewProject()")
        self.assertLess(new.index('appendingPathComponent("project.oncemore.json")'), new.index("sayNameTaken(url)"))
        self.assertLess(new.index("sayNameTaken(url)"), new.index("open(project: url)"))
        said = swift_func(self.swift, "func sayNameTaken(_ url: URL)")
        self.assertLess(said.index('"Another Name…"'), said.index('"Open That Project"'))      # (the first: Return)
        self.assertIn("nameNewProject()", said)

    def test_the_mac_stays_awake_while_a_job_runs(self):
        busy = swift_func(self.swift, "func setBusy(_ text: String?)")
        self.assertIn("beginActivity(options: [.userInitiated, .idleSystemSleepDisabled]", busy)
        self.assertIn("endActivity(a)", busy)
        self.assertIn("setBusy(nil)", swift_func(self.swift, "func open(project url: URL)"))

    def test_a_notification_when_a_long_job_ends(self):
        s = self.swift
        self.assertIn("import UserNotifications", s)
        self.assertIn('add(self, name: "oncemoreNotify")', s)
        note = swift_func(s, "func notifyJobEnded(")
        for part in ("if NSApp.isActive { return }", "requestUserAttention", "dockTile.badgeLabel",
                     "UNUserNotificationCenter.current()", "requestAuthorization(options: [.alert, .sound])",
                     "UNNotificationRequest("):
            self.assertIn(part, note)
        self.assertIn("dockTile.badgeLabel = nil", swift_func(s, "func applicationDidBecomeActive("))
        self.assertIn("-framework UserNotifications", read("macos", "build_app.sh"))

    def test_the_web_view_keeps_its_storage(self):
        self.assertNotIn(".nonPersistent()", self.swift)
        self.assertIn("config.websiteDataStore = .default()", self.swift)

    def test_the_wrapper_speaks_japanese(self):
        s = self.swift
        self.assertIn('Locale.preferredLanguages.first?.lowercased().hasPrefix("ja")', s)
        for en, ja in (("About oncemore", "oncemore について"), ("Hide oncemore", "oncemore を隠す"),
                       ("Quit oncemore", "oncemore を終了"), ("Starting…", "起動しています…"),
                       ("My DVD", "マイ DVD"), ("Cancel", "キャンセル"), ("File", "ファイル"),
                       ("Name the new DVD project folder", "新しい DVD プロジェクトのフォルダ名を付けてください")):
            self.assertIn(f'L("{en}", "{ja}")', s)
        # every English word the wrapper shows goes through L()
        for bare in ('mi("Quit oncemore"', 'showMessage("oncemore", "Starting…")', 'withTitle: "Cancel"',
                     '= "My DVD"', '"label": "Undo"'):
            self.assertNotIn(bare, s)
        self.assertEqual(self.plist["CFBundleDevelopmentRegion"], "en")
        self.assertEqual(self.plist["CFBundleLocalizations"], ["en", "ja"])

    def test_the_error_page_says_the_engines_reason(self):
        page = swift_func(self.swift, "func showError(")
        self.assertIn("AppDelegate.reason(detail)", page)
        self.assertIn('id="reason"', page)
        # the ffmpeg advice only when the engine's words are about ffmpeg
        cond = page.index("AppDelegate.aboutFfmpeg(detail) ?")
        self.assertLess(cond, page.index("brew install ffmpeg-full"))
        self.assertLess(page.index("brew install ffmpeg-full"), page.index(') : ""'))
        self.assertEqual(page.count("brew install ffmpeg-full"), 2)          # (en, ja)
        about = swift_func(self.swift, "static func aboutFfmpeg(")
        self.assertIn('contains("ffmpeg")', about)
        self.assertIn("exit code \\(status)", self.swift)

    def test_a_project_opened_from_the_finder(self):
        # (§212 adds the app's own type, a folder named *.oncemore, its Owner;
        # folders and JSON files stay only offered, and no type claims .json)
        types = [t for t in self.plist["CFBundleDocumentTypes"]
                 if t["LSItemContentTypes"] != ["io.github.kajisho5.oncemore.project"]]
        self.assertEqual(sorted(c for t in types for c in t["LSItemContentTypes"]),
                         ["public.folder", "public.json"])
        self.assertEqual({t["LSHandlerRank"] for t in types}, {"Alternate"})
        self.assertNotIn("json", json.dumps(self.plist.get("UTExportedTypeDeclarations", [])))
        self.assertNotIn("CFBundleTypeExtensions", json.dumps(self.plist["CFBundleDocumentTypes"]))
        opened = swift_func(self.swift, "func application(_ application: NSApplication, open urls: [URL])")
        self.assertIn('url.lastPathComponent == "project.oncemore.json"', opened)
        self.assertIn('appendingPathComponent("project.oncemore.json")', opened)
        self.assertIn("refuseOpen(url)", opened)
        self.assertIn("pendingProject = dir", opened)
        self.assertIn("if let url = pendingProject", self.swift)


class TestPrefsApi(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-prefs-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)

    def test_round_trip(self):
        self.assertEqual(self.s.call("/api/prefs"), (200, {}))
        code, r = self.s.call("/api/prefs", "POST", {"theme": "light", "left-w": 300, "lang": "ja"})
        self.assertEqual((code, r), (200, {"theme": "light", "left-w": 300, "lang": "ja"}))
        code, r = self.s.call("/api/prefs", "POST", {"theme": None, "brightness": -2})
        self.assertEqual(r, {"left-w": 300, "lang": "ja", "brightness": -2})
        self.assertEqual(self.s.call("/api/prefs")[1], r)
        with open(os.path.join(self.s.config, "prefs.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), r)
        # the token is needed, as everywhere
        self.assertEqual(self.s.call("/api/prefs", token=False)[0], 401)

    def test_refused(self):
        for body in ({"Bad Key": 1}, {"x" * 50: 1}, {"theme": {"a": 1}}, {"theme": [1]},
                     {"theme": "x" * 201}, {f"k{i}": i for i in range(65)}):
            code, r = self.s.call("/api/prefs", "POST", body)
            self.assertEqual(code, 400, (body, r))
        self.assertEqual(self.s.call("/api/prefs")[1], {})

    def test_where_they_are_kept(self):
        with mock.patch.dict(os.environ, {"ONCEMORE_CONFIG": ""}), \
                mock.patch.object(settings.sys, "platform", "darwin"):
            self.assertEqual(settings._prefs_path(), os.path.expanduser(
                "~/Library/Application Support/oncemore/prefs.json"))
        with mock.patch.dict(os.environ, {"ONCEMORE_CONFIG": "", "XDG_CONFIG_HOME": "/x"}), \
                mock.patch.object(settings.sys, "platform", "linux"):
            self.assertEqual(settings._prefs_path(), "/x/oncemore/prefs.json")


class TestKeepAwake(unittest.TestCase):
    def run_job(self, mac):
        d = tempfile.mkdtemp(prefix="oncemore-awake-")
        self.addCleanup(shutil.rmtree, d, True)
        app = server.App(d)
        go = threading.Event()
        proc = mock.Mock()
        with mock.patch.object(server, "MAC", mac), \
                mock.patch.object(server.subprocess, "Popen", return_value=proc) as popen:
            job = app.start_job("transcode", lambda project, rep: go.wait(10), project=False)
            for _ in range(100):
                if popen.called or not mac:
                    break
                threading.Event().wait(0.02)
            self.assertFalse(proc.terminate.called)       # (held while the job runs)
            go.set()
            job.thread.join(10)
        self.assertTrue(job.done)
        return popen, proc

    def test_caffeinate_around_a_job_on_macos(self):
        popen, proc = self.run_job(True)
        popen.assert_called_once()
        args = popen.call_args[0][0]
        self.assertTrue(args[0].endswith("caffeinate"), args)
        self.assertEqual(args[1:], ["-i", "-w", str(os.getpid())])
        proc.terminate.assert_called_once()

    def test_nothing_elsewhere(self):
        popen, _ = self.run_job(False)
        popen.assert_not_called()


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestMacBasicsPage(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-macpage-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def page(self, browser, **kw):
        kw.setdefault("viewport", {"width": 1400, "height": 900})
        kw.setdefault("locale", "en-US")
        ctx = browser.new_context(**kw)
        page = ctx.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        return page

    def go(self, page):
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.locator(".stage .el.button").first.wait_for(timeout=120000)

    def wait(self, page, test, what):
        for _ in range(100):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def launch(self, p):
        from .test_gui import TestGuiBrowser
        return TestGuiBrowser.launch(self, p)

    FAKE_JOB = """
      window.__jobDone = false;
      const realFetch = window.fetch;
      window.fetch = (url, opts) => {
        const u = String(url);
        const reply = (o) => Promise.resolve(new Response(JSON.stringify(o), { status: 200, headers: { "Content-Type": "application/json" } }));
        if (u.startsWith("/api/build")) return reply({ job: "j1" });
        if (u.startsWith("/api/jobs/j1")) return reply(window.__jobDone
          ? { events: [{ event: "error", message: "the disc is too big" }], next: 1, done: true, ok: false }
          : { events: [], next: 0, done: false });
        return realFetch(url, opts);
      };
    """

    def test_busy_hook_beforeunload_and_notification(self):
        with sync_playwright() as p:
            browser = self.launch(p)
            page = self.page(browser)
            page.add_init_script(self.FAKE_JOB + """
              window.__notes = [];
              window.Notification = function (title, o) { window.__notes.push([title, o.body]); };
              window.Notification.permission = "granted";
              document.hasFocus = () => false;
            """)
            self.go(page)
            unload = "(() => { const e = new Event('beforeunload', { cancelable: true }); window.dispatchEvent(e); return e.defaultPrevented; })()"
            self.assertIsNone(page.evaluate("window.oncemoreBusy()"))
            self.assertFalse(page.evaluate(unload))
            page.evaluate("startBuild()")
            self.wait(page, lambda: page.evaluate("window.oncemoreBusy()") == "Building the disc", "busy")
            self.assertTrue(page.evaluate(unload))
            page.evaluate("window.__jobDone = true")
            self.wait(page, lambda: page.evaluate("window.oncemoreBusy()") is None, "done")
            self.assertFalse(page.evaluate(unload))
            self.wait(page, lambda: page.evaluate("window.__notes.length"), "notified")
            self.assertEqual(page.evaluate("window.__notes"), [["The build failed", "the disc is too big"]])
            self.assertEqual(page.errors, [])
            browser.close()

    def test_the_app_is_told(self):
        """In the Mac app (window.webkit.messageHandlers): oncemoreBusy
        {busy, text, lang} when a job starts and ends, oncemoreNotify
        {title, body} when it ends; Japanese when the page is."""
        with sync_playwright() as p:
            browser = self.launch(p)
            page = self.page(browser, locale="ja-JP")
            page.add_init_script(self.FAKE_JOB + """
              window.__posts = [];
              const h = (name) => ({ postMessage: (m) => window.__posts.push([name, JSON.parse(m)]) });
              window.webkit = { messageHandlers: { oncemoreBusy: h("busy"), oncemoreNotify: h("notify") } };
            """)
            self.go(page)
            page.evaluate("startBuild()")
            self.wait(page, lambda: ["busy", {"busy": True, "text": "ディスクをビルド中", "lang": "ja"}]
                      in page.evaluate("window.__posts"), "busy posted")
            page.evaluate("window.__jobDone = true")
            self.wait(page, lambda: ["notify", {"title": "ビルドに失敗しました", "body": "the disc is too big"}]
                      in page.evaluate("window.__posts"), "notify posted")
            self.wait(page, lambda: ["busy", {"busy": False, "text": "", "lang": "ja"}]
                      in page.evaluate("window.__posts"), "idle posted")
            browser.close()

    def test_preferences_kept_by_the_engine(self):
        with sync_playwright() as p:
            browser = self.launch(p)
            page = self.page(browser)
            self.go(page)
            page.keyboard.press(f"{pagekeys.mod(page)}+Comma")
            page.select_option("#pref-theme", "light")
            page.select_option("#pref-skin", "classic")
            page.keyboard.press("Escape")
            self.wait(page, lambda: self.s.call("/api/prefs")[1].get("skin") == "classic", "saved")
            self.assertEqual(self.s.call("/api/prefs")[1]["theme"], "light")
            self.s.call("/api/prefs", "POST", {"lang": "ja", "left-w": 333})
            # a new browser profile (the Mac app on another port): the same
            fresh = self.page(browser, color_scheme="dark")
            self.go(fresh)
            self.assertEqual(fresh.evaluate("document.documentElement.dataset.theme"), "light")
            self.assertEqual(fresh.evaluate("document.documentElement.dataset.skin"), "classic")
            self.assertEqual(fresh.evaluate("document.documentElement.lang"), "ja")
            self.assertAlmostEqual(fresh.locator("#p-left").bounding_box()["width"], 333, delta=2)
            # what only a browser had is handed to the engine
            old = self.page(browser)
            old.add_init_script("localStorage.setItem('oncemore.brightness', '4')")
            self.go(old)
            self.wait(old, lambda: self.s.call("/api/prefs")[1].get("brightness") == 4, "handed over")
            self.assertEqual(page.errors + fresh.errors + old.errors, [])
            browser.close()

    def test_auto_theme_follows_the_system(self):
        with sync_playwright() as p:
            browser = self.launch(p)
            dark = self.page(browser, color_scheme="dark")
            self.go(dark)
            # (Auto is chosen since 2.0; without a choice the page is dark, §495: tests/test_2_look.py)
            dark.keyboard.press(f"{pagekeys.mod(dark)}+Comma")
            dark.select_option("#pref-theme", "auto")
            dark.keyboard.press("Escape")
            self.wait(dark, lambda: self.s.call("/api/prefs")[1].get("theme") == "auto", "saved")
            self.assertIsNone(dark.evaluate("document.documentElement.dataset.theme"))
            dark.emulate_media(color_scheme="light")
            self.wait(dark, lambda: dark.evaluate("document.documentElement.dataset.theme") == "light", "follows")
            light = self.page(browser, color_scheme="light")
            self.go(light)
            self.assertEqual(light.evaluate("document.documentElement.dataset.theme"), "light")
            light.keyboard.press(f"{pagekeys.mod(light)}+Comma")
            self.assertEqual(light.locator("#pref-theme").input_value(), "auto")
            light.select_option("#pref-theme", "dark")             # chosen: stays
            light.keyboard.press("Escape")
            self.assertIsNone(light.evaluate("document.documentElement.dataset.theme"))
            browser.close()

    def test_nothing_cut_in_the_smallest_window(self):
        # the Mac app's smallest window: 960 x 600 (572 under the title bar)
        with sync_playwright() as p:
            browser = self.launch(p)
            page = self.page(browser, viewport={"width": 960, "height": 572})
            self.go(page)
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 960)
            self.assertLessEqual(page.locator("#p-right").bounding_box()["x"]
                                 + page.locator("#p-right").bounding_box()["width"], 960)
            # a wide window: the panels at their own widths (Properties 300, §463)
            wide = self.page(browser, viewport={"width": 1400, "height": 900})
            self.go(wide)
            self.assertAlmostEqual(wide.locator("#p-left").bounding_box()["width"], 1400 * 0.34, delta=3)
            self.assertAlmostEqual(wide.locator("#p-right").bounding_box()["width"], 300, delta=3)
            browser.close()


if __name__ == "__main__":
    unittest.main()
