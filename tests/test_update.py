"""Help > Check for Updates (DECISIONS §145): the latest release asked of
GitHub only when chosen, the Mac app's zip for this Mac downloaded and kept
only when it matches the SHA-256 the release lists. GitHub is played here
by a local server (http on 127.0.0.1, allowed for the test alone)."""

import hashlib
import http.server
import json
import os
import shutil
import tempfile
import threading
import unittest
from unittest import mock

from oncemore import __version__, update
from oncemore.errors import OncemoreError

from .test_gui import GuiServer

ZIP = b"PK\x03\x04 an app " * 4096


class FakeGitHub:
    def __init__(self, latest="99.0.0", names=None, good=True):
        self.latest = latest
        self.names = names or [f"Oncemore-{latest}-AppleSilicon.zip",
                               f"Oncemore-{latest}-Intel.zip"]
        self.good = good
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                base = f"http://127.0.0.1:{self.server.server_address[1]}"
                if self.path == "/latest":
                    body = json.dumps({
                        "tag_name": "v" + fake.latest, "body": "New: things",
                        "html_url": base + "/release",
                        "assets": [{"name": n, "size": len(ZIP),
                                    "browser_download_url": f"{base}/dl/{n}"} for n in fake.names]
                        + [{"name": "SHA256SUMS", "browser_download_url": base + "/sums"}]}).encode()
                elif self.path == "/sums":
                    digest = hashlib.sha256(ZIP if fake.good else b"other").hexdigest()
                    body = "".join(f"{digest}  {n}\n" for n in fake.names).encode()
                elif self.path.startswith("/dl/"):
                    body = ZIP
                elif self.path == "/away":
                    self.send_response(302)
                    self.send_header("Location", "http://example.com/x.zip")
                    self.end_headers()
                    return
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class TestUpdate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-update-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def github(self, **kw):
        gh = FakeGitHub(**kw)
        self.addCleanup(gh.close)
        for p in (mock.patch.object(update, "API_URL", gh.base + "/latest"),
                  mock.patch.object(update, "HOSTS", ("127.0.0.1",)),
                  mock.patch.object(update, "SCHEMES", ("http",))):
            p.start()
            self.addCleanup(p.stop)
        return gh

    def test_check(self):
        self.github()
        r = update.check(machine="arm64")
        self.assertEqual((r["current"], r["latest"], r["newer"]), (__version__, "99.0.0", True))
        self.assertEqual(r["asset"]["name"], "Oncemore-99.0.0-AppleSilicon.zip")
        self.assertEqual(update.check(machine="x86_64")["asset"]["name"],
                         "Oncemore-99.0.0-Intel.zip")

    def test_not_newer(self):
        self.github(latest=__version__)
        r = update.check(machine="arm64")
        self.assertFalse(r["newer"])

    def test_old_names(self):
        # up to 1.4.0 the zips were named for the CPU architecture
        self.github(names=["Oncemore-99.0.0-arm64.zip"])
        self.assertEqual(update.check(machine="arm64")["asset"]["name"],
                         "Oncemore-99.0.0-arm64.zip")
        self.assertIsNone(update.check(machine="x86_64")["asset"])

    def test_download_checked(self):
        self.github()
        asset = update.check(machine="arm64")["asset"]
        seen = []
        path = update.download(asset, self.tmp, progress=lambda g, t: seen.append((g, t)))
        with open(path, "rb") as f:
            self.assertEqual(f.read(), ZIP)
        self.assertEqual(seen[-1], (len(ZIP), len(ZIP)))
        self.assertTrue(update.download(asset, self.tmp).endswith("-2.zip"))   # (not over it)

    def test_bad_checksum_not_kept(self):
        self.github(good=False)
        asset = update.check(machine="arm64")["asset"]
        with self.assertRaisesRegex(OncemoreError, "does not match its SHA-256"):
            update.download(asset, self.tmp)
        self.assertEqual(os.listdir(self.tmp), [])

    def test_only_github(self):
        gh = self.github()
        with self.assertRaisesRegex(OncemoreError, "refused a redirect to example.com"):
            update._open(gh.base + "/away")
        with self.assertRaisesRegex(OncemoreError, "not a GitHub address"):
            update._open("http://example.com/")
        # the real allowlist: HTTPS to GitHub
        mock.patch.stopall()
        self.assertTrue(update._allowed("https://api.github.com/repos/x"))
        self.assertFalse(update._allowed("http://api.github.com/repos/x"))
        self.assertFalse(update._allowed("https://github.com.evil.example/x"))

    def test_mac_kind(self):
        self.assertEqual(update.mac_kind("arm64"), "AppleSilicon")
        self.assertEqual(update.mac_kind("x86_64"), "Intel")


class TestAppUpdate(unittest.TestCase):
    def test_endpoints(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-update-app-")
        self.addCleanup(shutil.rmtree, tmp, True)
        gh = FakeGitHub()
        self.addCleanup(gh.close)
        downloads = os.path.join(tmp, "Downloads")
        os.makedirs(downloads)
        s = GuiServer(os.path.join(tmp, "p"))
        self.addCleanup(s.close)
        with mock.patch.object(update, "API_URL", gh.base + "/latest"), \
                mock.patch.object(update, "HOSTS", ("127.0.0.1",)), \
                mock.patch.object(update, "SCHEMES", ("http",)), \
                mock.patch.object(update, "mac_kind", lambda machine=None: "Intel"), \
                mock.patch.object(update, "downloads_dir", lambda: downloads), \
                mock.patch("oncemore.gui.server.sys.platform", "linux"):
            # nothing to download before a check
            self.assertEqual(s.call("/api/update_download", "POST", {})[0], 400)
            code, r = s.call("/api/update_check", "POST", {})
            self.assertEqual(code, 200, r)
            self.assertTrue(r["newer"])
            self.assertEqual(r["asset"]["name"], "Oncemore-99.0.0-Intel.zip")
            self.assertEqual(s.call("/api/update_download", "POST", {})[0], 200)
            for _ in range(200):
                st = s.call("/api/update_status")[1]
                if st["state"] != "running":
                    break
                threading.Event().wait(0.05)
            self.assertEqual(st["state"], "done", st)
            self.assertEqual(st["path"], os.path.join(downloads, "Oncemore-99.0.0-Intel.zip"))
            self.assertEqual(s.call("/api/update_reveal", "POST", {})[0], 200)

    def test_dialog(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("needs playwright")
        from .test_gui import TestGuiBrowser
        tmp = tempfile.mkdtemp(prefix="oncemore-update-ui-")
        self.addCleanup(shutil.rmtree, tmp, True)
        gh = FakeGitHub()
        self.addCleanup(gh.close)
        downloads = os.path.join(tmp, "Downloads")
        os.makedirs(downloads)
        s = GuiServer(os.path.join(tmp, "p"))
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {})
        with mock.patch.object(update, "API_URL", gh.base + "/latest"), \
                mock.patch.object(update, "HOSTS", ("127.0.0.1",)), \
                mock.patch.object(update, "SCHEMES", ("http",)), \
                mock.patch.object(update, "mac_kind", lambda machine=None: "AppleSilicon"), \
                mock.patch.object(update, "downloads_dir", lambda: downloads), \
                mock.patch("oncemore.gui.server.sys.platform", "linux"), \
                sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{s.base}/#token={s.app.token}")
            page.wait_for_function("() => typeof window.oncemoreCommand === 'function'")
            page.evaluate("window.oncemoreCommand('check_updates')")
            page.click("#up-check")
            page.wait_for_selector("#up-download:not([hidden])")
            self.assertIn("oncemore 99.0.0 が出ています", page.inner_text("#up-result"))
            page.click("#up-download")
            page.wait_for_selector("#up-reveal", timeout=30000)
            self.assertIn("Oncemore-99.0.0-AppleSilicon.zip", page.inner_text("#up-result"))
            self.assertTrue(os.path.isfile(os.path.join(downloads, "Oncemore-99.0.0-AppleSilicon.zip")))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
