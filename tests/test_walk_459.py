"""What the walk through files, saving and building found (DECISIONS §459)."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests import test_assistant
from tests.test_assistant import sync_playwright, until


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestFiles(unittest.TestCase):
    setUp = test_assistant.TestAssistant.setUp
    open = test_assistant.TestAssistant.open
    project = test_assistant.TestAssistant.project

    def dialogs(self, page, answer):
        said = []
        page.on("dialog", lambda d: (said.append(d.message), d.accept() if answer else d.dismiss()))
        return said

    def video(self, path, seconds):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=red:s=160x90:r=25:d={seconds}",
                        "-c:v", "mpeg4", path], check=True)

    def test_the_folder_moved_keeps_the_edits(self):
        moved = self.dir + "-moved"
        self.addCleanup(shutil.rmtree, moved, ignore_errors=True)
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            said = self.dialogs(page, True)
            self.project(page)
            os.rename(self.dir, moved)
            page.evaluate("commit((p) => { p.titles[1].name = 'Edited'; })")
            page.locator("#save-find").wait_for(timeout=30000)
            self.assertIn(self.dir, page.locator("#save-banner").inner_text())
            self.assertFalse(os.path.exists(self.dir))
            page.evaluate("""async (path) => { if (await leaveProjectOk()) projectSwitched(await api('/api/switch', { method: 'POST', body: { path } })); }""", moved)
            until(page, "S.saveState === 'saved' && S.project.titles[1].name === 'Edited'")
            self.assertEqual(len(said), 1)
            with open(os.path.join(moved, "project.oncemore.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["titles"][1]["name"], "Edited")
            self.assertEqual(errors, [])
            browser.close()

    def test_a_missing_video_is_not_replaced_by_a_guess(self):
        os.remove(os.path.join(self.dir, "media", "show.mp4"))
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("replaceAssetBox()")
            self.assertEqual(page.input_value("#ra-from"), "media/show.mp4")
            self.assertEqual(page.input_value("#ra-to"), "")
            self.assertTrue(page.locator("#ra-ok").is_disabled())
            new = os.path.join(self.dir, "chosen.mp4")
            self.video(new, 3)
            with page.expect_file_chooser() as fc:
                page.click("#ra-choose")
            fc.value.set_files(new)
            until(page, "document.querySelector('#ra-to')?.value === 'media/chosen.mp4'")
            page.click("#ra-ok")
            until(page, "document.querySelector('#modal').hidden")
            self.assertEqual(self.project(page)["titles"][1]["source"], "media/chosen.mp4")
            self.assertEqual(errors, [])
            browser.close()

    def test_the_same_name_again(self):
        folder = os.path.join(self.dir, "output")
        os.makedirs(folder)
        new = os.path.join(folder, "show.mp4")
        self.video(new, 3)
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            said = self.dialogs(page, True)
            # (the same file once more is not asked about)
            with page.expect_file_chooser() as fc:
                page.evaluate("pickUpload('', false, () => { S.came = true; })")
            fc.value.set_files(os.path.join(self.dir, "media", "show.mp4"))
            until(page, "S.came === true")
            self.assertEqual(said, [])
            with page.expect_file_chooser() as fc:
                page.evaluate("pickUpload('', false, () => {})")
            fc.value.set_files(new)
            until(page, "S.project.titles[1].source === 'media/show-3.mp4'")
            self.assertIn("show.mp4", said[0])
            self.assertTrue(os.path.exists(os.path.join(self.dir, "media", "show.mp4")))
            # chapters that are now after the end: one line, and gone in one press
            self.project(page)
            page.evaluate("runCheck()")
            page.locator("[data-past-del='t1']").wait_for(timeout=60000)
            self.assertEqual(page.locator("#modal-body .issues li").count(), 1)
            page.locator("[data-past-del='t1']").click()
            self.assertEqual(len(self.project(page)["titles"][1]["chapters"]), 2)
            self.assertEqual(errors, [])
            browser.close()

    def test_a_file_changed_outside_is_read_again(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("probe('media/show.mp4')")
            until(page, "S.probes['media/show.mp4']?.duration > 70")
            page.evaluate("window.dispatchEvent(new Event('blur')); S.stamps.of")
            self.video(os.path.join(self.dir, "media", "show.mp4"), 3)
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            until(page, "S.fileRev?.['media/show.mp4'] === 1")
            page.evaluate("probe('media/show.mp4')")
            until(page, "S.probes['media/show.mp4']?.duration < 4")
            self.assertIn("v=1", page.evaluate("imgUrl('frame', { path: 'media/show.mp4', t: 0 })"))
            self.assertEqual(errors, [])
            browser.close()

    def test_a_path_typed_before_the_folders_come_stays(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            folders = re.compile(r"/api/(reopen_)?dirs\?")      # (2.0 lists a disc to burn with the discs in the folders)
            for command in ("import_disc", "link_files", "burn_image"):
                with self.subTest(command):
                    first = []
                    page.route(folders, lambda route: first.append(route) if not first else route.continue_())
                    page.evaluate(f"void runCommand('{command}')")
                    page.locator("#fb-path").wait_for()
                    until(page, "true")
                    page.fill("#fb-path", self.dir)
                    for _ in range(1200):
                        if first:
                            break
                        page.wait_for_timeout(50)
                    self.assertTrue(first, "no folder was asked for")
                    first[0].continue_()
                    page.locator("#fb-list [data-dir]").first.wait_for()
                    self.assertEqual(page.input_value("#fb-path"), self.dir)
                    page.press("#fb-path", "Enter")
                    page.locator("#fb-list [data-dir=media]").wait_for()
                    page.unroute(folders)
                    page.evaluate("closeModal()")
            self.assertEqual(errors, [])
            browser.close()

    def test_the_build_panel_keeps_its_height_while_a_job_runs(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.set_viewport_size({"width": 1400, "height": 700})
            page.evaluate("S.queueSeen = new Set(); select('build')")
            page.locator("#sidebar .build-panel").wait_for()
            size = "(() => { const e = document.querySelector('#sidebar .build-panel'); return [e.clientHeight, e.scrollHeight]; })()"
            before = page.evaluate(size)
            page.evaluate("""() => { S.job = { id: "j1", done: false }; S.jobNext = 0;
              S.jobEvents = Array.from({ length: 60 }, (_, i) => ({ event: "step", step: "encode", item: "t" + i, message: "step " + i }));
              renderAll(); }""")
            now = page.evaluate(size)
            page.screenshot(path=os.environ["SHOT"]) if os.environ.get("SHOT") else None
            self.assertGreaterEqual(now[0], min(before[0], now[1]) - 2, (before, now))
            self.assertGreaterEqual(now[0], now[1] - 2, "the settings are cut off")
            # how the job goes is seen without scrolling, right under the buttons
            self.assertGreater(page.locator("#build-job").evaluate("(e) => e.offsetHeight"), 0)
            top = page.locator("#build-job").evaluate("(e) => [e.getBoundingClientRect().top, document.querySelector('#sidebar').getBoundingClientRect().bottom]")
            self.assertLess(top[0], top[1] - 100)
            # with more steps than fit, the one under way is on top, and so is how it ended
            self.assertIn("t59", page.locator("#build-job .steps li").first.inner_text())
            page.evaluate("""() => { S.job.done = true; S.job.ok = false;
              S.jobEvents.push({ event: "error", message: "no" }); renderAll(); }""")
            seen = page.locator("#build-error-head").evaluate("(e) => e.getBoundingClientRect().bottom")
            self.assertLess(seen, top[1])
            page.evaluate("S.job = null")
            self.assertEqual(errors, [])
            browser.close()

    def test_no_drive_is_said_before_the_build(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            said = self.dialogs(page, False)
            page.evaluate("S.drivesAsked = true; S.drives = []; S.buildKind = 'disc'; startBuild()")
            self.assertEqual(len(said), 1)
            self.assertIsNone(page.evaluate("S.job || null"))
            # the thin picture in the app's language, with the way out of it
            self.assertIn("2 枚", page.evaluate("warnText('average video bitrate is only 1.21 Mbit/s; expect visible compression artefacts', {})"))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
