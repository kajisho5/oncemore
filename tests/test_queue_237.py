"""A queue of builds (DECISIONS §237): builds of this project or others,
kept by the server and run one after another (one job at a time); waiting
ones moved or removed, the running one cancelled, each told once when it
ends; the page picks the queue up again when it is opened again; and
`oncemore queue` builds several projects from the command line."""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from oncemore import buildqueue, scaffold, tools
from oncemore.gui import server as guiserver

from .helpers import run_cli
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


def sample(folder, label):
    scaffold.init(folder)
    path = os.path.join(folder, "project.oncemore.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    data["disc"]["label"] = label
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


class FakeBuilds:
    """build_output replaced: each build waits until it is let go (or
    cancelled), and says which project it built."""

    def __init__(self):
        self.go = {}
        self.order = []
        self.lock = threading.Lock()

    def release(self, label):
        with self.lock:
            self.go.setdefault(label, threading.Event()).set()

    def __call__(self, project, kind, fmt, rep, **kw):
        label = project.disc.label
        with self.lock:
            self.order.append((label, kind, fmt, kw.get("fast")))
            ev = self.go.setdefault(label, threading.Event())
        rep.step("encode", f"Encoding {label}", item="t1")
        while not ev.wait(0.05):
            tools.check_cancelled()
        return {"iso": os.path.join(project.base_dir, "output", f"{label}.iso"), "iso_bytes": 1}


class TestQueueApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-queue-"))
        for name in ("a", "b", "c"):
            sample(os.path.join(cls.root, name), name.upper())
        broken = os.path.join(cls.root, "broken")
        os.makedirs(broken)
        with open(os.path.join(broken, "project.oncemore.json"), "w") as f:
            json.dump({"disc": {"label": "BROKEN"}}, f)          # (no titles: not a project)
        os.makedirs(os.path.join(cls.root, "empty"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, True)

    def setUp(self):
        self.fake = FakeBuilds()
        patch = mock.patch.object(buildqueue, "build_output", self.fake)
        patch.start()
        self.addCleanup(patch.stop)
        self.s = GuiServer(os.path.join(self.root, "a"))
        self.addCleanup(self.s.close)
        self.addCleanup(self.finish)

    def finish(self):
        """Nothing of this test runs on into the next: what waits is taken out, what runs is let go and awaited."""
        for e in self.queue():
            if e["state"] == "waiting":
                self.s.call("/api/queue_remove", "POST", {"id": e["id"]})
        for x in "ABC":
            self.fake.release(x)
        self.until(lambda: all(e["state"] not in ("waiting", "running") for e in self.queue()), "all of it over")

    def queue(self):
        return self.s.call("/api/queue")[1]["queue"]

    def states(self):
        return [(e["name"], e["state"]) for e in self.queue()]

    def until(self, test, what):
        for _ in range(200):
            if test():
                return
            time.sleep(0.05)
        raise AssertionError(f"{what}: {self.states()}")

    def add(self, name=None, **body):
        if name:
            body["path"] = os.path.join(self.root, name)
        return self.s.call("/api/queue", "POST", body)

    def test_one_after_another(self):
        code, r = self.add(kind="iso", format="dvd", fast=True)   # (this project: at once)
        self.assertEqual(code, 200, r)
        self.until(lambda: self.states() == [("A", "running")], "A runs")
        self.assertEqual(self.add("b")[0], 200)
        self.assertEqual(self.add("c", kind="folder")[0], 200)
        self.assertEqual(self.states(), [("A", "running"), ("B", "waiting"), ("C", "waiting")])
        self.until(lambda: self.queue()[0].get("step"), "A's first step")
        q = self.queue()
        self.assertEqual(q[0]["dir"], os.path.join(self.root, "a"))
        self.assertEqual((q[0]["kind"], q[0]["format"], q[0]["fast"]), ("iso", "dvd", True))
        self.assertEqual((q[2]["kind"], q[2]["format"]), ("folder", "dvd"))   # (its own mode)
        self.assertEqual(q[0]["step"]["message"], "Encoding A")
        # the job running is the queue's, named so to a page opened again
        job = self.s.call("/api/state")[1]["job"]
        self.assertEqual((job["kind"], job["queue"]), ("iso", q[0]["id"]))
        # one job at a time: Start, a transcode, are refused while it runs
        code, r = self.s.call("/api/build", "POST", {"kind": "iso"})
        self.assertEqual((code, r["code"]), (422, "busy"))
        # C before B; the running one cannot be moved or removed
        code, r = self.s.call("/api/queue_move", "POST", {"id": q[2]["id"], "step": -1})
        self.assertEqual(code, 200, r)
        self.assertEqual([e["name"] for e in r["queue"]], ["A", "C", "B"])
        self.assertEqual(self.s.call("/api/queue_move", "POST",
                                     {"id": q[0]["id"], "step": 1})[1]["code"], "queue_not_waiting")
        self.assertEqual(self.s.call("/api/queue_remove", "POST",
                                     {"id": q[0]["id"]})[1]["code"], "queue_running")
        # B taken out
        code, r = self.s.call("/api/queue_remove", "POST", {"id": q[1]["id"]})
        self.assertEqual([e["name"] for e in r["queue"]], ["A", "C"])
        self.fake.release("A")
        self.until(lambda: self.states() == [("A", "done"), ("C", "running")], "C next")
        self.assertEqual(self.queue()[0]["output"], os.path.join(self.root, "a", "output", "A.iso"))
        self.fake.release("C")
        self.until(lambda: self.states() == [("A", "done"), ("C", "done")], "all done")
        self.assertEqual(self.fake.order, [("A", "iso", "dvd", True), ("C", "folder", "dvd", False)])
        self.assertIsNone(self.s.call("/api/state")[1]["job"])
        r = self.s.call("/api/queue_clear", "POST", {})[1]
        self.assertEqual(r["queue"], [])

    def test_failure_and_cancel_do_not_stop_the_queue(self):
        self.add("b")
        self.until(lambda: self.states() == [("B", "running")], "B runs")
        self.add("broken")
        self.add("c")
        b = self.queue()[0]["id"]
        code, r = self.s.call("/api/queue_cancel", "POST", {"id": b})
        self.assertEqual(code, 200, r)
        # the broken project fails when its turn comes; C runs after it
        self.until(lambda: self.states() == [("B", "cancelled"), ("BROKEN", "failed"),
                                             ("C", "running")], "C after the others")
        q = self.queue()
        self.assertEqual(q[1]["code"], "schema_invalid")
        self.assertTrue(q[1]["error"])
        self.assertEqual(self.s.call("/api/queue_cancel", "POST", {"id": b})[1]["code"],
                         "queue_not_running")
        self.fake.release("C")
        self.until(lambda: self.states()[-1] == ("C", "done"), "C done")
        self.assertEqual([x[0] for x in self.fake.order], ["B", "C"])

    def test_refused(self):
        for body, code in (({"kind": "disc"}, "queue_burn"),
                           ({"path": os.path.join(self.root, "empty")}, "queue_no_project")):
            st, r = self.s.call("/api/queue", "POST", body)
            self.assertEqual((st, r["code"]), (422, code), r)
        self.assertEqual(self.s.call("/api/queue", "POST", {"kind": "dvd"})[0], 400)
        self.assertEqual(self.s.call("/api/queue_remove", "POST", {"id": "nope"})[1]["code"],
                         "queue_gone")
        self.assertEqual(self.queue(), [])

    def test_web_and_mp4_are_folders(self):
        self.add(format="web", kind="iso")
        self.until(lambda: self.states() == [("A", "running")], "A runs")
        self.add("b", format="mp4")
        q = self.queue()
        self.assertEqual([(e["format"], e["kind"]) for e in q], [("web", "folder"), ("mp4", "folder")])

    def test_a_job_ending_starts_the_queue(self):
        """A build started with Start while builds wait: the queue goes on
        when it ends."""
        app = self.s.app
        ev = threading.Event()
        app.start_job("iso", lambda project, rep: ev.wait(10) and {})
        self.add("b")
        self.assertEqual(self.states(), [("B", "waiting")])
        ev.set()
        self.until(lambda: self.states() == [("B", "running")], "B runs")


class TestQueueCli(unittest.TestCase):
    def test_several_projects(self):
        root = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-queue-cli-"))
        self.addCleanup(shutil.rmtree, root, True)
        good = os.path.join(root, "good")
        scaffold.init(good)
        broken = os.path.join(root, "broken")
        os.makedirs(broken)
        with open(os.path.join(broken, "project.oncemore.json"), "w") as f:
            json.dump({"disc": {"label": "X"}}, f)
        rc, out, _ = run_cli("queue", broken, good, "--fast", "--json")
        self.assertEqual(rc, 1, out)
        res = [json.loads(x) for x in out.splitlines() if x.strip()][-1]
        self.assertEqual(res["failed"], 1)
        self.assertEqual([b["ok"] for b in res["builds"]], [False, True])
        self.assertEqual(res["builds"][0]["code"], "schema_invalid")
        iso = res["builds"][1]["output"]
        self.assertEqual(iso, os.path.join(good, "output", "SAMPLE_DISC.iso"))
        self.assertGreater(os.path.getsize(iso), 1 << 20)
        rc, out, err = run_cli("queue", os.path.join(root, "nothing"))
        self.assertEqual(rc, 2, err)


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
class TestQueueBrowser(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-queue-ui-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        for name in ("a", "b"):
            sample(os.path.join(self.root, name), name.upper())
        self.fake = FakeBuilds()
        patch = mock.patch.object(buildqueue, "build_output", self.fake)
        patch.start()
        self.addCleanup(patch.stop)
        self.s = GuiServer(os.path.join(self.root, "a"))
        self.addCleanup(self.s.close)
        self.addCleanup(lambda: [self.fake.release(x) for x in "AB"])

    def until(self, page, js, what):
        for _ in range(200):
            if page.evaluate(js):
                return
            page.wait_for_timeout(50)
        raise AssertionError(what)

    def test_queue_in_the_build_panel(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_context(locale="en-US").new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            notes = """window.__posts = [];
              const h = (name) => ({ postMessage: (m) => window.__posts.push([name, JSON.parse(m)]) });
              window.webkit = { messageHandlers: { oncemoreBusy: h("busy"), oncemoreNotify: h("notify") } };"""
            page.add_init_script(notes)
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.locator(".stage .el.button").first.wait_for(timeout=120000)
            page.evaluate("window.oncemoreCommand('win_build')")
            page.locator("#sidebar #queue-add").wait_for()
            self.assertIn("Nothing waits", page.inner_text("#queue-box"))
            # a burn cannot wait in the queue
            page.check("#sidebar input[name=kind][value=disc]")
            self.assertTrue(page.is_disabled("#queue-add"))
            page.check("#sidebar input[name=kind][value=iso]")
            page.click("#queue-add")
            page.locator("#queue-box .q-running").wait_for()
            self.assertEqual(page.evaluate("window.oncemoreBusy()"), "Building the projects in the queue")
            # another project, through the folder chooser
            page.click("#queue-other")
            page.fill("#fb-path", os.path.join(self.root, "b"))
            page.locator("#fb-path").dispatch_event("change")
            page.click("#fb-ok")
            page.locator("#queue-box .q-waiting").wait_for()
            self.assertIn("B", page.inner_text("#queue-box .q-waiting"))
            # opened again: the queue is there, and A is not followed as this project's Start
            page.reload()
            page.locator(".stage .el.button").first.wait_for(timeout=120000)
            page.evaluate("window.oncemoreCommand('win_build')")
            page.locator("#queue-box .q-waiting").wait_for()
            self.assertEqual(page.locator("#queue-box .q-running").count(), 1)
            self.assertIsNone(page.evaluate("S.job"))
            self.fake.release("A")
            page.locator("#queue-box .q-done").wait_for()
            self.fake.release("B")
            self.until(page, "document.querySelectorAll('#queue-box .q-done').length === 2", "both done")
            self.until(page, "window.oncemoreBusy() === null", "not busy")
            # one notification per build, each with its disc's name
            self.until(page, "window.__posts.filter((x) => x[0] === 'notify').length === 2", "notified")
            page.wait_for_timeout(1500)
            self.assertEqual([x[1] for x in page.evaluate("window.__posts") if x[0] == "notify"],
                             [{"title": "A build in the queue is done", "body": "A"},
                              {"title": "A build in the queue is done", "body": "B"}])
            page.click("#queue-clear")
            page.locator("#queue-box >> text=Nothing waits").wait_for()
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
