"""Audit #253 items 35-42 (DECISIONS §263-§266): Start and Burn clicked
twice start one job; a video that cannot be read says so and is read again
on Read it again; the player's menus and the exact preview after a failure
or a change of menu; a failed job's last step; a title button's times; the
layer break after a title is renamed or deleted, or the disc made smaller."""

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

# api() answered in the page for the paths given: each a delay (ms) and an
# answer, or an error; every call counted in window.__calls
STUB = """(stubs) => {
  window.__calls = {}; const real = window.api;
  window.api = (path, opts) => {
    const key = Object.keys(stubs).find((k) => path.startsWith(k));
    if (!key) return real(path, opts);
    window.__calls[key] = (window.__calls[key] || 0) + 1;
    const s = stubs[key], n = window.__calls[key];
    const fail = s.fail_first ? n === 1 : s.fail;
    return new Promise((ok, no) => setTimeout(() => fail
      ? no(Object.assign(new Error("stubbed failure"), { status: 500 })) : ok(s.answer), s.delay || 0));
  };
}"""


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
class TestAudit263(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-263-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def put(self, data):
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)

    def open(self, p, view="title"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors, dialogs = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def dialog(d):
            dialogs.append(d.message)
            d.accept()
        page.on("dialog", dialog)
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
        if view == "title":
            page.click(".nav-item[data-view=title][data-id=t1]")
        return browser, page, errors, dialogs

    def wait(self, page, test, what):
        for _ in range(100):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    # -- item 35
    def test_start_clicked_twice_posts_once(self):
        with sync_playwright() as p:
            browser, page, errors, dialogs = self.open(p, view=None)
            page.evaluate(STUB, {"/api/build": {"delay": 400, "answer": {"job": "j1"}},
                                 "/api/jobs/": {"answer": {"events": [], "next": 0, "done": True, "ok": True}}})
            page.evaluate("() => { startBuild(); startBuild(); }")
            page.wait_for_timeout(1000)
            self.assertEqual(page.evaluate("() => window.__calls['/api/build']"), 1)
            self.assertEqual(dialogs, [])
            self.assertEqual(errors, [])
            browser.close()

    def test_burn_clicked_twice_posts_once_and_keeps_its_job(self):
        with sync_playwright() as p:
            browser, page, errors, dialogs = self.open(p, view=None)
            page.evaluate(STUB, {"/api/drives": {"answer": {"drives": []}},
                                 "/api/burn_image": {"delay": 400, "answer": {"job": "b1"}},
                                 "/api/jobs/": {"answer": {"events": [], "next": 0, "done": False}}})
            page.evaluate("""() => burnImageRun({ path: "/x/disc.iso", kind: "dvd", bytes: 4096 })""")
            page.locator("#bi-go").wait_for()
            page.evaluate("() => { $('#bi-go').click(); $('#bi-go').click(); }")
            page.wait_for_timeout(1200)
            self.assertEqual(page.evaluate("() => window.__calls['/api/burn_image']"), 1)
            self.assertEqual(page.evaluate("() => S.burnImage.lanes[0].job?.id"), "b1")
            self.assertEqual(page.locator("#bi-error").count(), 0)
            self.assertEqual(errors, [])
            browser.close()

    # -- items 36, 37
    def test_unreadable_video_said_and_read_again(self):
        media = os.path.join(self.dir, "media")
        with open(os.path.join(media, "broken.mp4"), "wb") as f:
            f.write(b"not a video at all" * 100)
        data = self.project()
        data["titles"][0]["source"] = "media/broken.mp4"
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors, dialogs = self.open(p)
            page.locator("#probe-error").wait_for()
            self.assertIn("broken.mp4 could not be read.", page.locator("#probe-error").inner_text())
            self.assertEqual(page.locator("#timeline").count(), 0)
            page.locator("#tl-error").wait_for()
            # the file made good: Read it again shows the title
            shutil.copy(os.path.join(media, "sample_a.mp4"), os.path.join(media, "broken.mp4"))
            page.click("#probe-retry")
            page.locator("#timeline").wait_for()
            self.assertEqual(page.locator("#probe-error").count(), 0)
            self.assertEqual(errors, [])
            browser.close()

    # -- item 38
    def test_player_menu_failure_not_kept(self):
        with sync_playwright() as p:
            browser, page, errors, dialogs = self.open(p, view=None)
            page.evaluate(STUB, {"/api/sim_menu": {"fail_first": True, "answer": {"ok": 1}}})
            got = page.evaluate("""async () => {
                S.simMenus = {};
                try { await simMenu("main"); } catch (e) { }
                await new Promise((r) => setTimeout(r, 50));
                const second = await simMenu("main");
                return [window.__calls["/api/sim_menu"], second.ok]; }""")
            self.assertEqual(got, [2, 1])
            # Restart forgets the menus drawn
            page.evaluate("() => select('sim')")
            page.locator("#sim-restart").wait_for()
            page.evaluate("() => { S.simMenus = { main: window.__drawn = Promise.resolve(1) }; }")
            page.click("#sim-restart")
            # (the player may have asked for the menu anew by now: that is another answer)
            self.assertFalse(page.evaluate("() => S.simMenus.main === window.__drawn"))
            self.assertEqual(errors, [])
            browser.close()

    # -- item 39
    def test_exact_preview_not_shown_on_another_view(self):
        with sync_playwright() as p:
            browser, page, errors, dialogs = self.open(p, view=None)
            page.evaluate("() => select('menu', 'main')")
            page.locator("#stage").wait_for()
            page.evaluate(STUB, {"/api/preview": {"delay": 400, "answer": {"image": "data:,"}}})
            page.evaluate("() => { requestPreview('main', null); select('title', 't1'); }")
            page.wait_for_timeout(800)
            self.assertIsNone(page.evaluate("() => S.preview"))
            # two asked on the same menu: the later one only
            page.evaluate("() => select('menu', 'main')")
            page.locator("#stage").wait_for()
            page.evaluate(STUB, {"/api/preview": {"delay": 300, "answer": {"image": "data:,1"}}})
            page.evaluate("() => requestPreview('main', null)")
            page.evaluate(STUB, {"/api/preview": {"delay": 50, "answer": {"image": "data:,2"}}})
            page.evaluate("() => requestPreview('main', null)")
            page.wait_for_timeout(700)                          # (the earlier one's answer is back too)
            self.wait(page, lambda: page.evaluate("() => S.preview?.image") == "data:,2", "the later preview")
            self.assertEqual(errors, [])
            browser.close()

    # -- item 40
    def test_failed_job_last_step_not_done(self):
        with sync_playwright() as p:
            browser, page, errors, dialogs = self.open(p, view=None)
            marks = page.evaluate("""() => {
                const out = [];
                for (const ok of [false, true]) {
                  S.job = { id: "x", done: true, ok, elapsed: 3 };
                  S.jobEvents = [{ event: "step", step: "encode", item: "t1", message: "Encoding" },
                                 { event: "progress", step: "encode", item: "t1", fraction: 1 },
                                 { event: "step", step: "author", message: "Authoring" },
                                 { event: "progress", step: "author", fraction: 0.4 },
                                 ...(ok ? [] : [{ event: "error", message: "it broke" }])];
                  const div = document.createElement("div"); document.body.append(div);
                  try { renderBuild(div); } catch (e) { }
                  out.push([...div.querySelectorAll(".steps li")].map((li) =>
                    [li.querySelector(".label .muted").textContent, li.className, li.querySelector(".progress div").style.width]));
                  div.remove();
                }
                S.job = null; S.jobEvents = []; return out; }""")
            self.assertEqual(marks[0], [["✕", "step-failed", "40%"], ["✓", "", "100%"]])
            self.assertEqual(marks[1], [["✓", "", "100%"], ["✓", "", "100%"]])
            self.assertEqual(errors, [])
            browser.close()

    # -- item 41
    def test_title_button_times_checked(self):
        data = self.project()
        data["titles"][0]["buttons"] = [{"id": "b1", "start": 2, "end": 5, "x": 100, "y": 100,
                                         "width": 100, "height": 40, "action": "title:t2"}]
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors, dialogs = self.open(p)
            page.locator("[data-tbtn='0'] [data-k=end]").wait_for(state="attached")
            set_ = """([k, v]) => { const i = document.querySelector(`[data-tbtn='0'] [data-k=${k}]`);
                i.value = v; i.dispatchEvent(new Event("change")); }"""
            for k, v in (("end", "abc"), ("end", "00:00:01"), ("start", "9"), ("start", "1:x")):
                page.evaluate(set_, [k, v])
                page.wait_for_timeout(300)
            self.assertEqual(dialogs, ["Type a time as 00:01:30 or 90.5 (seconds).",
                                       "The end must be after the start.",
                                       "The end must be after the start.",
                                       "Type a time as 00:01:30 or 90.5 (seconds)."])
            page.evaluate(set_, ["end", "00:00:07"])
            self.wait(page, lambda: self.project()["titles"][0]["buttons"][0].get("end") == 7,
                      "a good end saved")
            self.assertEqual(self.project()["titles"][0]["buttons"][0]["start"], 2)
            self.assertEqual(errors, [])
            browser.close()

    # -- item 42
    def test_layer_break_follows_its_title(self):
        data = self.project()
        data["disc"]["target"] = "DVD9"
        data["disc"]["layer_break"] = "t1:2"
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors, dialogs = self.open(p, view=None)
            got = page.evaluate("""() => {
                const p = { disc: { layer_break: "t1:2" }, titles: [], menus: [] };
                renameRefs(p, "title", "t1", "show");
                const renamed = p.disc.layer_break;
                renameRefs(p, "title", "t2", "other");
                const kept = p.disc.layer_break;
                dropRefs(p, new Set(["title:show"]), "show");
                return [renamed, kept, p.disc.layer_break ?? null]; }""")
            self.assertEqual(got, ["show:2", "show:2", None])
            # the disc made a DVD-5: no layer break left
            page.evaluate("() => select('disc')")
            page.locator("select[data-k=target]").wait_for()
            page.select_option("select[data-k=target]", "DVD5")
            self.wait(page, lambda: "layer_break" not in self.project()["disc"],
                      "the layer break dropped")
            self.assertEqual(self.project()["disc"]["target"], "DVD5")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
