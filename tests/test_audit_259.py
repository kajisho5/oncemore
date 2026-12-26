"""Audit issue #253, items 27 to 34 (DECISIONS §259, §260): a subtitle
track's offset written into a new file, never into one another track reads
(and never twice after Undo); a burn's progress that does not answer once
is asked again; joining clips says what of the title's sound and angles
goes; the Build panel keeps what is typed while a job runs; a clip's In or
Out that is not a time is refused; File > Burn disc image while a burn runs
shows that burn."""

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

SRT = "1\n00:00:05,000 --> 00:00:07,000\nhello\n"

# a running burn (or build) the page follows: /api/jobs/J1 answers as the
# test says (window.__job), or fails as window.__fail says, once per call
FAKE_JOBS = """() => {
  window.__job = { events: [], next: 0, done: false, ok: null, elapsed: 1, remaining: null };
  window.__fail = [];
  window.__calls = 0;
  const real = window.api;
  window.api = async (url, o) => {
    if (url.startsWith('/api/jobs/J1')) {
      window.__calls += 1;
      const f = window.__fail.shift();
      if (f !== undefined) { const e = new Error(f ? 'no such job' : 'Failed to fetch'); if (f) e.status = f; throw e; }
      return JSON.parse(JSON.stringify(window.__job));
    }
    if (url.startsWith('/api/disc_image')) return { path: 'output/x.iso', kind: 'dvd', bytes: 1000 };
    return real(url, o);
  };
}"""


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class TestAudit259(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-259-"))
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

    def open(self, p, view=".nav-item[data-view=title][data-id=t1]"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors, said = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (said.append((d.type, d.message)),
                                     d.accept() if not getattr(self, "decline", False) else d.dismiss()))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors, said

    def until(self, page, js, what=None):
        for _ in range(300):
            if page.evaluate(f"() => !!({js})"):
                return
            page.wait_for_timeout(100)
        raise AssertionError(what or js)

    def said_more(self, page, said, n, what):
        for _ in range(300):
            if len(said) > n:
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    # -- item 27 ----------------------------------------------------------------
    def test_converting_a_shifted_track_keeps_the_file_it_reads(self):
        """A track with an offset, made a SubRip file: written to a new file.
        The file it read stays as it was, so another track reading it is not
        shifted, and Undo (the old file with its offset) shows the same."""
        src = os.path.join(self.dir, "media", "a.srt")
        with open(src, "w", encoding="utf-8") as f:
            f.write(SRT)
        data = self.project()
        data["titles"][0]["subtitles"] = [{"file": "media/a.srt", "offset": "2"}]
        data["titles"][1]["subtitles"] = [{"file": "media/a.srt"}]
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p)
            page.locator("#sub-editor #sub-convert").wait_for(timeout=60000)
            page.click("#sub-editor #sub-convert")
            self.until(page, "S.project.titles[0].subtitles[0].file !== 'media/a.srt'", "not converted")
            new = page.evaluate("S.project.titles[0].subtitles[0]")
            self.assertEqual(new, {"file": "media/a-2.srt"})
            self.assertEqual(page.evaluate("S.project.titles[1].subtitles"), [{"file": "media/a.srt"}])
            with open(src, encoding="utf-8") as f:
                self.assertEqual(f.read(), SRT)          # (the file read stays as it was)
            with open(os.path.join(self.dir, "media", "a-2.srt"), encoding="utf-8") as f:
                self.assertIn("00:00:03,000 --> 00:00:05,000", f.read())   # (the offset taken off)
            # Undo: the track reads a.srt with its offset again, a.srt untouched
            page.evaluate("undo()")
            self.assertEqual(page.evaluate("S.project.titles[0].subtitles[0]"),
                             {"file": "media/a.srt", "offset": "2"})
            with open(src, encoding="utf-8") as f:
                self.assertEqual(f.read(), SRT)
            self.assertEqual(errors, [])
            browser.close()

    # -- item 28 ----------------------------------------------------------------
    def test_burn_progress_not_answering_once_is_asked_again(self):
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p)
            page.evaluate(FAKE_JOBS)
            page.evaluate("window.__fail = [0, 503]")        # (not reached, then an error)
            page.evaluate("burnImageRun({path: 'output/x.iso', kind: 'dvd', bytes: 1000}, 0, {id: 'J1', device: null, done: false})")
            self.until(page, "window.__calls >= 4", "not asked again")
            self.assertEqual(page.locator("#bi-error").count(), 0)
            self.assertFalse(page.evaluate("S.burnImage.lanes[0].job.done"))
            self.assertEqual(page.evaluate("busyKind()"), "burn")
            # it ends: the result as the server says it
            page.evaluate("window.__job = {events: [{event: 'result'}], next: 1, done: true, ok: true, elapsed: 3}")
            self.until(page, "S.burnImage.lanes[0].job.done", "not done")
            self.assertEqual(page.evaluate("S.burnImage.lanes[0].copies"), 1)
            self.assertEqual(page.locator("#bi-error").count(), 0)
            # the job gone (the app started again): given up at once, as a build is
            page.evaluate("window.__job = {events: [], next: 0, done: false, elapsed: 1}; window.__fail = [404]; window.__calls = 0")
            page.evaluate("burnImageRun({path: 'output/x.iso', kind: 'dvd', bytes: 1000}, 0, {id: 'J1', device: null, done: false})")
            self.until(page, "S.burnImage.lanes[0].job.done", "a lost job not given up")
            page.locator("#bi-error").wait_for()
            self.assertEqual(errors, [])
            browser.close()

    # -- item 29 ----------------------------------------------------------------
    def test_joining_clips_says_what_of_the_sound_goes(self):
        data = self.project()
        data["titles"][0]["audio_tracks"] = [{"source": "media/sample_a.mp4"},
                                             {"source": "media/sample_b.mp4"}]
        data["titles"][0]["audio"] = {"codec": "ac3", "bitrate": "192k", "passthrough": True}
        data["titles"][1]["audio"] = {"codec": "dts"}
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p)
            page.locator("#clip-add").wait_for(timeout=60000)
            # declined: nothing changes
            self.decline = True
            page.select_option("#clip-add", "media/sample_b.mp4")
            self.said_more(page, said, 0, "nothing asked")
            kind, msg = said[-1]
            self.assertEqual(kind, "confirm")
            self.assertIn("sound tracks (2)", msg)
            self.assertIn("AC-3", msg)
            t1 = page.evaluate("S.project.titles[0]")
            self.assertNotIn("clips", t1)
            self.assertEqual(len(t1["audio_tracks"]), 2)
            self.assertTrue(t1["audio"]["passthrough"])
            self.assertEqual(page.input_value("#clip-add"), "")
            # accepted: joined, and what cannot go with clips is gone
            self.decline = False
            page.select_option("#clip-add", "media/sample_b.mp4")
            self.until(page, "S.project.titles[0].clips", "not joined")
            t1 = page.evaluate("S.project.titles[0]")
            self.assertNotIn("audio_tracks", t1)
            self.assertNotIn("passthrough", t1["audio"])
            # a DTS title: its sound is encoded again (AC-3, the default), said first
            page.click(".nav-item[data-view=title][data-id=t2]")
            page.locator("#clip-add").wait_for(timeout=60000)
            n = len(said)
            page.select_option("#clip-add", "media/sample_a.mp4")
            self.until(page, "S.project.titles[1].clips", "not joined")
            self.assertEqual(len(said), n + 1)
            self.assertIn("DTS", said[-1][1])
            self.assertNotIn("codec", page.evaluate("S.project.titles[1].audio || {}"))
            # the project as joined: nothing of the sound left that the check refuses
            data = page.evaluate("S.project")
            self.assertEqual(errors, [])
            browser.close()
        from oncemore.project import build_project, ProjectError
        try:
            build_project(data, self.path, check_files=False)
        except ProjectError as e:
            bad = [i for i in e.issues if ".audio" in str(i.get("path"))]
            self.assertEqual(bad, [])

    def test_joining_clips_asks_nothing_when_nothing_goes(self):
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p)
            page.locator("#clip-add").wait_for(timeout=60000)
            page.select_option("#clip-add", "media/sample_b.mp4")
            self.until(page, "S.project.titles[0].clips", "not joined")
            self.assertEqual(said, [])
            self.assertEqual(errors, [])
            browser.close()

    # -- item 30 ----------------------------------------------------------------
    def test_build_panel_keeps_what_is_typed_while_a_job_runs(self):
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p)
            page.evaluate(FAKE_JOBS)
            page.evaluate("window.__job.events = [{event: 'step', step: 'encode', item: 't1', message: 'Encoding t1'}]; window.__job.next = 1")
            page.evaluate("select('build')")
            page.locator("#outfolder").wait_for()
            page.evaluate("S.job = {id: 'J1', done: false}; S.jobEvents = []; S.jobNext = 0; pollJob()")
            self.until(page, "document.querySelector('#sidebar .steps')", "no steps")
            page.click("#outfolder")
            page.keyboard.type("discs")
            page.evaluate("""window.__job.events = [{event: 'progress', step: 'encode', item: 't1', fraction: 0.5}];
                             window.__job.next = 2""")
            self.until(page, "document.querySelector('#sidebar .steps').textContent.includes('50%')", "not updated")
            page.wait_for_timeout(1200)
            self.assertEqual(page.input_value("#outfolder"), "discs")
            self.assertEqual(page.evaluate("document.activeElement.id"), "outfolder")
            self.assertTrue(page.is_disabled("#start"))
            page.locator("#cancel-job").wait_for()
            # it ends: Build again, and the result; still what was typed
            page.evaluate("window.__job = {events: [{event: 'result', iso: '/x/output/a.iso', iso_bytes: 1000}], next: 3, done: true, ok: true, elapsed: 3}")
            page.locator("#sidebar .result-ok").wait_for()
            self.assertFalse(page.is_disabled("#start"))
            self.assertEqual(page.locator("#cancel-job").count(), 0)
            self.assertEqual(page.input_value("#outfolder"), "discs")
            page.click("#reveal")            # (bound: says nothing, throws nothing)
            self.assertEqual(errors, [])
            browser.close()

    # -- item 31 ----------------------------------------------------------------
    def test_clip_in_that_is_not_a_time_is_refused(self):
        data = self.project()
        t1 = data["titles"][0]
        t1["clips"] = [{"source": t1.pop("source"), "out": "00:00:05.000"},
                       {"source": "media/sample_b.mp4"}]
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p)
            page.locator("tr[data-clip='0'] [data-cf=in]").wait_for(timeout=60000)
            page.fill("tr[data-clip='0'] [data-cf=in]", "abc")
            page.press("tr[data-clip='0'] [data-cf=in]", "Tab")
            self.said_more(page, said, 0, "nothing said")
            self.assertEqual(said[-1][0], "alert")
            self.assertIn("00:01:30", said[-1][1])
            clips = page.evaluate("S.project.titles[0].clips")
            self.assertNotIn("in", clips[0])
            self.assertNotIn("NaN", json.dumps(clips))
            # (the field is drawn again once the alert is away)
            self.until(page, "document.querySelector(`tr[data-clip='0'] [data-cf=in]`)?.value === ''", "what was refused stays in the field")
            # a time is still taken
            page.fill("tr[data-clip='0'] [data-cf=in]", "1.5")
            page.press("tr[data-clip='0'] [data-cf=in]", "Tab")
            self.until(page, "S.project.titles[0].clips[0].in === '00:00:01.500'", "a time not taken")
            self.assertEqual(errors, [])
            browser.close()

    # -- item 34 ----------------------------------------------------------------
    def test_burn_image_command_while_a_burn_runs_shows_it(self):
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p)
            page.evaluate(FAKE_JOBS)
            page.evaluate("burnImageRun({path: 'output/x.iso', kind: 'dvd', bytes: 1000}, 0, {id: 'J1', device: null, done: false})")
            page.locator("#bi-path").wait_for()
            page.evaluate("closeModal()")
            page.evaluate("runCommand('burn_image')")
            page.locator("#bi-path").wait_for()
            self.assertEqual(page.inner_text("#bi-path"), "output/x.iso")
            self.assertEqual(page.locator("#fb-list").count(), 0)
            page.locator("#cancel-job").wait_for()
            # another image chosen meanwhile (a double click in an old dialog): the burn stays
            page.evaluate("burnImageRun({path: 'output/y.iso', kind: 'dvd', bytes: 2000})")
            self.assertEqual(page.inner_text("#bi-path"), "output/x.iso")
            self.assertEqual(page.evaluate("S.burnImage.lanes[0].job.id"), "J1")
            self.assertEqual(page.evaluate("busyKind()"), "burn")
            calls = page.evaluate("window.__calls")
            self.until(page, f"window.__calls > {calls}", "no longer followed")
            # it ends: the command chooses an image again
            page.evaluate("window.__job = {events: [{event: 'result'}], next: 1, done: true, ok: true, elapsed: 3}")
            self.until(page, "S.burnImage.lanes[0].job.done", "not done")
            page.evaluate("closeModal(); runCommand('burn_image')")
            page.locator("#fb-list").wait_for()
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
