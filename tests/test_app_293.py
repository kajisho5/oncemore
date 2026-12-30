"""Audit #253 item 89 (DECISIONS §293): Cancel's question while a job runs
is asked in the page, not in the browser's own dialog, which stops the
page's scripts while it is open: the job's progress goes on being read
while the question waits."""

import shutil
import tempfile
import unittest

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

# api() answered in the page for the paths given, every call counted in
# window.__calls and its body kept in window.__bodies
STUB = """(stubs) => {
  window.__calls = {}; window.__bodies = {}; const real = window.api;
  window.api = (path, opts) => {
    const key = Object.keys(stubs).find((k) => path.startsWith(k));
    if (!key) return real(path, opts);
    window.__calls[key] = (window.__calls[key] || 0) + 1;
    (window.__bodies[key] = window.__bodies[key] || []).push(opts?.body ?? null);
    // (a job that was told to stop says so from then on, as the engine's does)
    const told = (window.__bodies["/api/job/cancel"] || []).some((b) => b && path.startsWith(`/api/jobs/${b.job}`));
    return Promise.resolve(told ? { ...stubs[key], cancelling: true } : stubs[key]);
  };
}"""

RUNNING = {"events": [], "next": 0, "done": False, "elapsed": 5}


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
class TestJobAsk(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-293-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def open(self, p):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors, dialogs = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def dialog(d):
            # (a native dialog is kept open a while, as a person reading it
            # would: the page's scripts stop meanwhile)
            dialogs.append(d.message)
            page.wait_for_timeout(1500)
            d.dismiss()
        page.on("dialog", dialog)
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
        return browser, page, errors, dialogs

    def calls(self, page, key):
        return page.evaluate(f"() => window.__calls[{key!r}] || 0")

    def more_calls(self, page, key, before, n):
        """The page asks for `key` n times more while the question waits (a
        busy Mac took longer than the 1.5 s once allowed; DECISIONS §444)."""
        page.wait_for_function("([key, n]) => (window.__calls[key] || 0) >= n", arg=[key, before + n],
                               timeout=30000)
        self.assertEqual(page.locator(".job-ask").count(), 1)

    def test_burn_cancel_asked_in_page_while_the_writers_go_on(self):
        with sync_playwright() as p:
            browser, page, errors, dialogs = self.open(p)
            page.evaluate(STUB, {"/api/drives": {"drives": [{"device": "A", "name": "A"},
                                                            {"device": "B", "name": "B"}]},
                                 "/api/jobs/": RUNNING,
                                 "/api/job/cancel": {"job": "a1", "cancelling": True}})
            page.evaluate("""() => burnImageRun({ path: "/x/disc.iso", kind: "dvd", bytes: 4096 },
                0, { id: "a1", device: "A" }, [{ id: "b1", device: "B" }])""")
            page.locator(".bi-cancel[data-lane='0']").wait_for()
            page.click(".bi-cancel[data-lane='0']")
            ask = page.locator(".job-ask")
            ask.wait_for(timeout=3000)
            self.assertEqual(dialogs, [])
            self.assertIn("Stop burning?", ask.inner_text())
            # both writers' progress is still read while the question waits
            before = self.calls(page, "/api/jobs/")
            self.more_calls(page, "/api/jobs/", before, 3)
            self.assertEqual(self.calls(page, "/api/job/cancel"), 0)
            # the burn dialog stays behind it
            self.assertFalse(page.evaluate("() => $('#modal').hidden"))
            page.click("#job-ask-yes")
            page.wait_for_timeout(200)
            self.assertEqual(ask.count(), 0)
            self.assertEqual(page.evaluate("() => window.__bodies['/api/job/cancel']"), [{"job": "a1"}])
            self.assertTrue(page.evaluate("() => S.burnImage.lanes[0].job.cancelling"))
            self.assertFalse(page.evaluate("() => !!S.burnImage.lanes[1].job.cancelling"))
            self.assertEqual(errors, [])
            browser.close()

    def test_build_cancel_esc_keeps_going_then_stop(self):
        with sync_playwright() as p:
            browser, page, errors, dialogs = self.open(p)
            page.evaluate(STUB, {"/api/jobs/": RUNNING,
                                 "/api/job/cancel": {"job": "j1", "cancelling": True}})
            page.evaluate("""() => { S.job = { id: "j1", done: false }; S.jobEvents = []; S.jobNext = 0;
                select("build"); pollJob(); }""")
            page.locator("#cancel-job").wait_for()
            page.click("#cancel-job")
            page.locator(".job-ask").wait_for(timeout=3000)
            self.assertEqual(dialogs, [])
            self.assertIn("Stop this job?", page.locator(".job-ask").inner_text())
            before = self.calls(page, "/api/jobs/")
            self.more_calls(page, "/api/jobs/", before, 2)
            # Esc is Keep going: nothing is stopped
            page.keyboard.press("Escape")
            self.assertEqual(page.locator(".job-ask").count(), 0)
            self.assertEqual(self.calls(page, "/api/job/cancel"), 0)
            self.assertEqual(page.locator("#cancel-job").inner_text(), "Cancel")
            page.click("#cancel-job")
            page.click("#job-ask-yes")
            page.wait_for_function("() => $('#cancel-job')?.textContent === 'Stopping…'", timeout=3000)
            self.assertEqual(self.calls(page, "/api/job/cancel"), 1)
            self.assertEqual(page.evaluate("() => window.__bodies['/api/job/cancel']"), [{"job": "j1"}])
            self.assertEqual(dialogs, [])
            self.assertEqual(errors, [])
            page.evaluate("() => { S.job.done = true; }")
            browser.close()

    def test_cancel_stays_with_the_job_that_asked(self):
        with sync_playwright() as p:
            browser, page, errors, dialogs = self.open(p)
            page.evaluate(STUB, {"/api/job/cancel": {"job": "old", "cancelling": True}})
            for key, button in [("job", "#cancel-job"), ("transcoding", "#st-cancel")]:
                page.evaluate("""key => {
                  S[key] = { id: "old", done: false, text: "Old" };
                  if (key === "job") { S.jobEvents = []; select("build"); } else renderStatus();
                }""", key)
                page.click(button)
                page.locator(".job-ask").wait_for()
                page.evaluate("key => { S[key] = { id: 'new', done: false, text: 'New' }; }", key)
                page.click("#job-ask-yes")
                self.assertEqual(page.evaluate("() => window.__bodies['/api/job/cancel'].at(-1)"), {"job": "old"})
                self.assertFalse(page.evaluate("key => !!S[key].cancelling", key))
            self.assertEqual(self.calls(page, "/api/job/cancel"), 2)
            self.assertEqual((errors, dialogs), ([], []))
            browser.close()

    def test_queue_cancel_asked_in_page(self):
        entry = {"id": "q1", "state": "running", "name": "x", "dir": "/x", "format": "dvd",
                 "kind": "iso", "elapsed": 3}
        with sync_playwright() as p:
            browser, page, errors, dialogs = self.open(p)
            page.evaluate(STUB, {"/api/queue_cancel": {"queue": [dict(entry, cancelling=True)]},
                                 "/api/queue": {"queue": [entry]}})
            page.evaluate("() => select('build')")
            page.evaluate("(q) => queueShow(q)", [entry])
            page.locator("[data-q-cancel=q1]").wait_for()
            page.click("[data-q-cancel=q1]")
            page.locator(".job-ask").wait_for(timeout=3000)
            self.assertEqual(dialogs, [])
            before = self.calls(page, "/api/queue")
            self.more_calls(page, "/api/queue", before, 1)
            page.click("#job-ask-yes")
            page.wait_for_timeout(200)
            self.assertEqual(page.evaluate("() => window.__bodies['/api/queue_cancel']"), [{"id": "q1"}])
            self.assertEqual(errors, [])
            browser.close()

    def test_an_old_answer_does_not_take_a_build_off_the_queue(self):
        entry = {"id": "q1", "state": "running", "name": "x", "dir": "/x", "format": "dvd",
                 "kind": "iso", "elapsed": 3}
        with sync_playwright() as p:
            browser, page, errors, _ = self.open(p)
            got = page.evaluate("""async (q) => {
              const real = window.api; let first = null;
              window.api = (path, opts) => path !== "/api/queue" ? real(path, opts)
                : opts ? Promise.resolve({ queue: q }) : first ? Promise.resolve({ queue: q })
                : new Promise((r) => { first = r; });
              S.queueShown = S.queueShown || 0;
              const reading = loadQueue();                       // (asked before the build was added)
              queueShow((await api("/api/queue", { method: "POST" })).queue);
              first({ queue: [] }); await reading;
              const out = [S.queue.length, S.queueTimer !== null];
              clearTimeout(S.queueTimer); return out;
            }""", [entry])
            self.assertEqual(got, [1, True])
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
