"""The check for updates at start (DECISIONS §372): off until the person
answers the app's one question; when on, the app asks GitHub once a launch
and at most once a day, offers a newer version (what is new, Download, Later,
Skip this version) and says nothing when there is none or the check fails.
GitHub is played by a local server, or update.check is replaced: no test
reaches the network."""

import json
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from oncemore import __version__, settings, update
from oncemore.errors import OncemoreError

from .test_gui import GuiServer
from .test_update import FakeGitHub

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


class Config:
    """A config folder of the test's own, and no answer from the environment."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-upstart-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"ONCEMORE_CONFIG": os.path.join(self.tmp, "config")})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("ONCEMORE_UPDATE_AT_START", None)

    def settings_file(self):
        try:
            with open(os.path.join(self.tmp, "config", "settings.json"), encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}


class TestSettings(Config, unittest.TestCase):
    def test_off_until_answered(self):
        self.assertIsNone(settings.update_at_start())
        self.assertFalse(settings.update_check_due(time.time()))
        settings.set_update_at_start(False)
        self.assertIs(settings.update_at_start(), False)
        self.assertFalse(settings.update_check_due(time.time()))
        settings.set_update_at_start(True)
        self.assertIs(settings.update_at_start(), True)
        self.assertEqual(self.settings_file()["update_at_start"], True)
        with self.assertRaises(ValueError):
            settings.set_update_at_start("yes")

    def test_environment_answers(self):
        settings.set_update_at_start(True)
        with mock.patch.dict(os.environ, {"ONCEMORE_UPDATE_AT_START": "0"}):
            self.assertIs(settings.update_at_start(), False)
            self.assertFalse(settings.update_check_due(time.time()))
        settings.set_update_at_start(False)
        with mock.patch.dict(os.environ, {"ONCEMORE_UPDATE_AT_START": "1"}):
            self.assertIs(settings.update_at_start(), True)
        with mock.patch.dict(os.environ, {"ONCEMORE_UPDATE_AT_START": "maybe"}):
            self.assertIs(settings.update_at_start(), False)

    def test_once_a_day(self):
        settings.set_update_at_start(True)
        now = 1_800_000_000.0
        self.assertTrue(settings.update_check_due(now))
        settings.note_update_check(now)
        self.assertEqual(settings.update_last_check(), now)
        self.assertFalse(settings.update_check_due(now + 3600))
        self.assertFalse(settings.update_check_due(now + 24 * 3600 - 1))
        self.assertTrue(settings.update_check_due(now + 24 * 3600))
        # (a clock set back does not hold the check off for ever)
        self.assertTrue(settings.update_check_due(now - 3600))

    def test_skipped_version(self):
        self.assertIsNone(settings.update_skipped())
        settings.set_update_skipped("1.7.0")
        self.assertEqual(settings.update_skipped(), "1.7.0")
        for bad in ("<b>", "1.7.0; rm", 17):
            with self.assertRaises(ValueError):
                settings.set_update_skipped(bad)
        settings.set_update_skipped(None)
        self.assertIsNone(settings.update_skipped())


class Checks:
    """update.check replaced by a counter: what the server asked for."""

    def fake_check(self, fail=False, notes="New: things"):
        self.calls = []

        def check(machine=None):
            self.calls.append(machine)
            if fail:
                raise OncemoreError("cannot reach GitHub")
            return {"current": __version__, "latest": "99.0.0", "newer": True, "notes": notes,
                    "url": "https://github.com/kajisho5/oncemore/releases", "asset": None}
        p = mock.patch.object(update, "check", check)
        p.start()
        self.addCleanup(p.stop)


class TestServer(Config, Checks, unittest.TestCase):
    def server(self):
        s = GuiServer(os.path.join(self.tmp, f"p{len(os.listdir(self.tmp))}"))
        self.addCleanup(s.close)
        os.environ.pop("ONCEMORE_UPDATE_AT_START", None)     # (GuiServer's "no" taken away)
        return s

    def test_never_unless_on(self):
        self.fake_check()
        s = self.server()
        code, r = s.call("/api/update_prefs")
        self.assertEqual((code, r["at_start"], r["env"]), (200, None, False))
        self.assertEqual(s.call("/api/update_start_check", "POST", {})[1],
                         {"checked": False, "why": "off"})
        s.call("/api/update_prefs", "POST", {"at_start": False})
        self.assertEqual(s.call("/api/update_start_check", "POST", {})[1]["why"], "off")
        self.assertEqual(self.calls, [])
        self.assertNotIn("update_last_check", self.settings_file())

    def test_once_a_launch_and_a_day(self):
        self.fake_check()
        s = self.server()
        s.call("/api/update_prefs", "POST", {"at_start": True})
        code, r = s.call("/api/update_start_check", "POST", {})
        self.assertEqual(code, 200)
        self.assertTrue(r["checked"] and r["newer"])
        self.assertEqual((r["latest"], r["skipped"]), ("99.0.0", False))
        self.assertEqual(len(self.calls), 1)
        # the page loaded again: the same launch
        self.assertEqual(s.call("/api/update_start_check", "POST", {})[1]["why"], "launch")
        # another launch within the day
        self.assertEqual(self.server().call("/api/update_start_check", "POST", {})[1]["why"], "day")
        self.assertEqual(len(self.calls), 1)
        # a day later
        settings.note_update_check(time.time() - 24 * 3600 - 5)
        self.assertTrue(self.server().call("/api/update_start_check", "POST", {})[1]["checked"])
        self.assertEqual(len(self.calls), 2)

    def test_failure_is_quiet(self):
        self.fake_check(fail=True)
        s = self.server()
        s.call("/api/update_prefs", "POST", {"at_start": True})
        code, r = s.call("/api/update_start_check", "POST", {})
        self.assertEqual((code, r), (200, {"checked": True, "failed": True}))
        # (the failed check counts: not tried again within the day)
        self.assertEqual(self.server().call("/api/update_start_check", "POST", {})[1]["why"], "day")

    def test_skipped(self):
        self.fake_check()
        s = self.server()
        r = s.call("/api/update_prefs", "POST", {"at_start": True, "skip": "99.0.0"})[1]
        self.assertEqual((r["at_start"], r["skipped"]), (True, "99.0.0"))
        self.assertTrue(s.call("/api/update_start_check", "POST", {})[1]["skipped"])
        self.assertEqual(s.call("/api/update_prefs", "POST", {"skip": "<b>"})[0], 400)
        self.assertEqual(s.call("/api/update_prefs", "POST", {"at_start": 1})[0], 400)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp(Config, Checks, unittest.TestCase):
    def open(self, p, lang="en-US"):
        from .test_gui import TestGuiBrowser
        s = GuiServer(os.path.join(self.tmp, f"p{len(os.listdir(self.tmp))}"))
        self.addCleanup(s.close)
        os.environ.pop("ONCEMORE_UPDATE_AT_START", None)     # (GuiServer's "no" taken away)
        s.call("/api/new", "POST", {})
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=lang)
        page.errors, page.seen = [], []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.on("response", lambda r: page.seen.append(r.url.split("/api/", 1)[-1]))
        page.goto(f"{s.base}/#token={s.app.token}")
        page.wait_for_function("() => typeof window.oncemoreCommand === 'function'")
        return s, page

    def settled(self, page, after):
        """Wait for the start's requests up to `after`, and a little more."""
        for _ in range(300):
            if after in page.seen:
                break
            page.wait_for_timeout(100)
        else:
            raise AssertionError(f"the page did not ask for {after}: {page.seen}")
        page.wait_for_timeout(800)

    def modal(self, page):
        return not page.evaluate("document.getElementById('modal').hidden")

    def test_first_launch_question(self):
        self.fake_check()
        with sync_playwright() as p:
            # asked once; "Don't check" is remembered and nothing is asked of GitHub
            s, page = self.open(p)
            page.wait_for_selector("#up-ask-no")
            text = page.inner_text("#modal-body")
            self.assertIn("Check for updates when the app starts?", text)
            self.assertIn("api.github.com", text)
            self.assertIn("nothing about you is sent but what any download sends", text)
            page.click("#up-ask-no")
            page.wait_for_function("() => document.getElementById('modal').hidden")
            self.assertIs(self.settings_file()["update_at_start"], False)
            page.reload()
            self.settled(page, "update_prefs")
            self.assertFalse(self.modal(page))
            self.assertNotIn("update_start_check", page.seen)
            self.assertEqual(self.calls, [])
            # Preferences shows it, and turns it on
            page.evaluate("preferencesBox()")
            page.wait_for_function("() => document.getElementById('pref-update-start') && !document.getElementById('pref-update-start').checked")
            self.assertIn("Check for updates when the app starts", page.inner_text("#modal-body"))
            page.check("#pref-update-start")
            for _ in range(50):
                if self.settings_file().get("update_at_start") is True:
                    break
                page.wait_for_timeout(100)
            self.assertIs(self.settings_file()["update_at_start"], True)
            page.evaluate("closeModal()")
            self.assertEqual(page.errors, [])

    def test_yes_checks_now_and_is_remembered(self):
        self.fake_check()
        with sync_playwright() as p:
            s, page = self.open(p, "ja-JP")
            page.wait_for_selector("#up-ask-yes")
            self.assertIn("起動時にアップデートを確認しますか？", page.inner_text("#modal-body"))
            page.click("#up-ask-yes")
            page.wait_for_selector("#up-later")
            self.assertIs(self.settings_file()["update_at_start"], True)
            self.assertEqual(len(self.calls), 1)
            self.assertIn("oncemore 99.0.0 が出ています", page.inner_text("#modal-body"))
            page.click("#up-later")
            # not asked again, and not checked again in this launch
            page.reload()
            self.settled(page, "update_start_check")
            self.assertFalse(self.modal(page))
            self.assertEqual(len(self.calls), 1)
            # Help > Check for Updates has the same setting
            page.evaluate("window.oncemoreCommand('check_updates')")
            page.wait_for_function("() => document.getElementById('up-at-start')?.checked")
            self.assertIn("起動時にアップデートを確認する", page.inner_text("#modal-body"))
            self.assertEqual(page.errors, [])

    def test_off_no_check(self):
        settings.set_update_at_start(False)
        self.fake_check()
        with sync_playwright() as p:
            s, page = self.open(p)
            self.settled(page, "update_prefs")
            self.assertFalse(self.modal(page))
            self.assertNotIn("update_start_check", page.seen)
            self.assertEqual(self.calls, [])
            self.assertEqual(page.errors, [])

    def test_once_a_day(self):
        settings.set_update_at_start(True)
        settings.note_update_check(time.time() - 3600)
        self.fake_check()
        with sync_playwright() as p:
            s, page = self.open(p)
            self.settled(page, "update_start_check")
            self.assertFalse(self.modal(page))
            self.assertEqual(self.calls, [])
            self.assertEqual(page.errors, [])

    def test_failure_is_silent(self):
        settings.set_update_at_start(True)
        self.fake_check(fail=True)
        with sync_playwright() as p:
            s, page = self.open(p)
            self.settled(page, "update_start_check")
            self.assertEqual(len(self.calls), 1)
            self.assertFalse(self.modal(page))
            self.assertEqual(page.errors, [])

    def test_newer_version_offered(self):
        """What is new as text (HTML in it is not read), Later, Skip this
        version (remembered: not offered again), Download."""
        settings.set_update_at_start(True)
        gh = FakeGitHub()
        self.addCleanup(gh.close)
        downloads = os.path.join(self.tmp, "Downloads")
        os.makedirs(downloads)
        real = update.check
        calls = []

        def check(machine=None):
            calls.append(1)
            return dict(real(machine), notes="New: <img src=x onerror=\"window.__pwned=1\"> chapters")
        with mock.patch.object(update, "API_URL", gh.base + "/latest"), \
                mock.patch.object(update, "HOSTS", ("127.0.0.1",)), \
                mock.patch.object(update, "SCHEMES", ("http",)), \
                mock.patch.object(update, "check", check), \
                mock.patch.object(update, "mac_kind", lambda machine=None: "AppleSilicon"), \
                mock.patch.object(update, "downloads_dir", lambda: downloads), \
                mock.patch("oncemore.gui.server.sys.platform", "linux"), \
                sync_playwright() as p:
            # Later: nothing remembered
            s, page = self.open(p)
            page.wait_for_selector("#up-later")
            self.assertEqual(page.inner_text("#modal-body h2"), "oncemore 99.0.0 is available")
            notes = page.inner_text("#modal-body details")
            self.assertIn('New: <img src=x onerror="window.__pwned=1"> chapters', notes)
            self.assertEqual(page.locator("#modal-body img").count(), 0)
            self.assertIsNone(page.evaluate("window.__pwned"))
            self.assertTrue(page.is_visible("#up-skip"))
            page.click("#up-later")
            page.wait_for_function("() => document.getElementById('modal').hidden")
            self.assertNotIn("update_skip", self.settings_file())
            # Download (a launch a day later)
            settings.note_update_check(time.time() - 25 * 3600)
            s, page = self.open(p)
            page.wait_for_selector("#up-download")
            page.click("#up-download")
            page.wait_for_selector("#up-reveal", timeout=30000)
            self.assertTrue(os.path.isfile(os.path.join(downloads, "Oncemore-99.0.0-AppleSilicon.zip")))
            page.evaluate("closeModal()")
            # Skip this version: remembered, and not offered again
            settings.note_update_check(time.time() - 25 * 3600)
            s, page = self.open(p)
            page.wait_for_selector("#up-skip")
            page.click("#up-skip")
            page.wait_for_function("() => document.getElementById('modal').hidden")
            self.assertEqual(self.settings_file()["update_skip"], "99.0.0")
            settings.note_update_check(time.time() - 25 * 3600)
            s, page = self.open(p)
            self.settled(page, "update_start_check")
            self.assertFalse(self.modal(page))
            self.assertEqual(len(calls), 4)
            self.assertEqual(page.errors, [])


if __name__ == "__main__":
    unittest.main()
