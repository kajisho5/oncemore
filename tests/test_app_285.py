"""Audit issue #253, items 76, 82 and 84 (DECISIONS §285–§287): a title the
browser plays as it is plays at once, from its own file, with no preview copy
to wait for; the timeline's pictures are asked for as they come into view,
and those of a timeline drawn before stop loading; a title made of clips is
joined again only when its picture changes."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import tools

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

FFMPEG = tools.find("ffmpeg") is not None


def make_video(path, seconds=2, size="320x180", vcodec=("-c:v", "libx264", "-pix_fmt", "yuv420p"),
               acodec=("-c:a", "aac"), extra=(), rate=25):
    subprocess.run([tools.find("ffmpeg"), "-v", "error", "-y",
                    "-f", "lavfi", "-i", f"testsrc=size={size}:rate={rate}:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
                    *vcodec, *acodec, *extra, "-shortest", path], check=True)


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class TestDirectPlay(unittest.TestCase):
    """76: the source itself is the preview when the browser plays it."""

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-285-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.media = os.path.join(self.dir, "media")

    def proxies(self):
        d = os.path.join(self.dir, ".oncemore-cache", "proxy")
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def test_playable_source_is_ready_at_once(self):
        make_video(os.path.join(self.media, "phone.mp4"))
        make_video(os.path.join(self.media, "web.webm"),
                   vcodec=("-c:v", "libvpx", "-pix_fmt", "yuv420p"), acodec=("-c:a", "libopus"))
        for name, fmt in (("phone.mp4", "mp4"), ("web.webm", "webm")):
            q = f"path=media/{name}&format={fmt}"
            status, st = self.s.call(f"/api/proxy?{q}", "POST")
            self.assertEqual(status, 200, st)
            self.assertEqual(st, {"state": "ready", "fraction": 1.0, "direct": True})
            # (the <video> gets the file itself, with byte ranges)
            with open(os.path.join(self.media, name), "rb") as f:
                whole = f.read()
            url = f"/api/proxy?{q}&token={self.s.app.token}"
            self.assertEqual(self.s.call(url, token=False), (200, whole))
            self.assertEqual(self.s.call(url, token=False, headers={"Range": "bytes=10-99"}),
                             (206, whole[10:100]))
        self.assertEqual(self.proxies(), [])                 # no copy made

    def test_others_still_get_a_copy(self):
        # the other container, a picture of other pixels, a sound browsers
        # do not play: a copy, as before
        make_video(os.path.join(self.media, "anamorphic.mp4"), extra=("-vf", "setsar=32/27"))
        make_video(os.path.join(self.media, "ac3.mp4"), acodec=("-c:a", "ac3"))
        make_video(os.path.join(self.media, "h264.mkv"))
        for name in ("anamorphic.mp4", "ac3.mp4", "h264.mkv", "sample_a.mp4"):
            st = self.s.call(f"/api/proxy?path=media/{name}&format=mp4", "POST")[1]
            self.assertIn(st["state"], ("running", "ready"), (name, st))
            self.assertNotIn("direct", st, name)
        # (a webm asked for as mp4, an mp4 as webm: a copy too)
        make_video(os.path.join(self.media, "web.webm"),
                   vcodec=("-c:v", "libvpx", "-pix_fmt", "yuv420p"), acodec=("-c:a", "libopus"))
        self.assertNotIn("direct", self.s.call("/api/proxy?path=media/web.webm&format=mp4",
                                               "POST")[1])
        make_video(os.path.join(self.media, "phone.mp4"))
        self.assertNotIn("direct", self.s.call("/api/proxy?path=media/phone.mp4&format=webm",
                                               "POST")[1])


@unittest.skipUnless(PLAYWRIGHT and FFMPEG, "needs playwright and ffmpeg")
class TestApp285(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-285-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")
        self.media = os.path.join(self.dir, "media")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def put(self, data):
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)

    def open(self, p, view):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors

    def test_play_starts_without_a_copy(self):
        """76: Play on a title the browser plays as it is starts at once."""
        make_video(os.path.join(self.media, "phone.mp4"))
        make_video(os.path.join(self.media, "phone.webm"),
                   vcodec=("-c:v", "libvpx", "-pix_fmt", "yuv420p"), acodec=("-c:a", "libopus"))
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            mp4 = page.evaluate("""() => !!document.createElement('video')
                .canPlayType('video/mp4; codecs="avc1.42E01E, mp4a.40.2"')""")
            data = self.project()
            data["titles"][0]["source"] = "media/phone." + ("mp4" if mp4 else "webm")
            browser.close()
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.wait_for_selector("#play")
            page.wait_for_timeout(300)
            said = []
            page.on("response", lambda r: "/api/proxy" in r.url and r.request.method == "POST"
                    and said.append(r.json()))
            page.click("#play")
            page.wait_for_function("() => !document.querySelector('#player').hidden", timeout=10000)
            page.wait_for_function("() => document.querySelector('#player').currentTime > 0.2",
                                   timeout=10000)
            self.assertEqual([s["state"] for s in said], ["ready"])        # never "preparing"
            self.assertFalse(os.path.isdir(os.path.join(self.dir, ".oncemore-cache", "proxy")))
            self.assertEqual(errors, [])
            browser.close()

    def test_timeline_pictures_come_as_they_are_seen(self):
        """82: zooming a long title's timeline in does not ask for every picture,
        and the pictures of the zoom left are dropped."""
        make_video(os.path.join(self.media, "long.mp4"), seconds=1200, size="64x36", rate=2,
                   acodec=("-an",))
        data = self.project()
        data["titles"][0]["source"] = "media/long.mp4"
        data["titles"][0]["chapters"] = [0]
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.wait_for_selector("#tl-in")
            asked, dropped = [], []
            frame = lambda r: "/api/frame?" in r.url and "w=160" in r.url
            page.on("request", lambda r: frame(r) and asked.append(r.url))
            page.on("requestfailed", lambda r: frame(r) and dropped.append(r.url))
            page.evaluate("window.LEFT = []")
            for _ in range(6):                               # 2×, 4× … 64×
                page.evaluate("LEFT.push(...document.querySelectorAll('.tl-lane.video img'))")
                page.click("#tl-in")
                page.wait_for_timeout(150)
            page.wait_for_timeout(1500)
            shown = page.evaluate("document.querySelectorAll('.tl-lane.video img').length")
            self.assertEqual(shown, 201)                     # (the strip has all its pictures: 200, and the one it starts in; §472)
            # those in view and near it, fewer than one strip (1.6.17 asked for 757)
            self.assertLess(len(asked), 200, len(asked))
            # those of a zoom left before they came are dropped, not waited
            # for (1.6.17: none; the browser still waited on them seconds later)
            self.assertEqual(page.evaluate("LEFT.filter((im) => im.getAttribute('src')).length"), 0)
            self.assertGreater(page.evaluate("LEFT.length"), 0)
            if page.context.browser.browser_type.name == "chromium":     # (WebKit does not say so; §506)
                self.assertGreater(len(dropped), 0)
            self.assertEqual(errors, [])
            browser.close()

    def test_clips_joined_again_only_for_their_picture(self):
        """84: the sound's settings do not join the clips again; the bars colour does."""
        data = self.project()
        data["titles"][0].pop("source", None)
        data["titles"][0].pop("chapters", None)
        data["titles"][0]["clips"] = [{"source": "media/sample_a.mp4", "out": 1},
                                      {"source": "media/sample_b.mp4", "out": 1}]
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            joins = []
            page.on("request", lambda r: r.url.endswith("/api/clips") and joins.append(1))
            page.wait_for_selector("#play", timeout=120000)
            page.wait_for_timeout(500)
            n = len(joins)
            page.evaluate("""() => commit((p) => { p.titles[0].audio = { bitrate: 192 }; })""")
            page.wait_for_timeout(800)
            self.assertEqual(len(joins), n)
            self.assertTrue(page.is_visible("#play"))      # (no "Joining…" in its place)
            page.evaluate("""() => commit((p) => { p.titles[0].background_color = '#203040'; })""")
            page.wait_for_timeout(800)
            self.assertGreater(len(joins), n)                 # a new picture: joined again
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
