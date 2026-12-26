"""From DaVinci Resolve's menu to a project (DECISIONS §573; oncemore/resolve/oncemore.lua), played with a stand-in for Resolve."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from .engine20 import Case
from .test_dialogs_470 import over

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "oncemore", "resolve", "oncemore.lua")
STAND_IN = r"""
local S = { rendering = false, settings = {}, percent = PERCENT }
local timeline = {
  GetName = function() return NAME end,
  GetMarkers = function() return MARKERS end,
  GetStartFrame = function() return 216000 end,
  GetEndFrame = function() return 216360 end,
  GetSetting = function(_, k) return ({ timelineFrameRate = RATE, timelineResolutionWidth = WIDTH })[k] end,
}
local project = {
  GetCurrentTimeline = function() return HAS_TIMELINE and timeline or nil end,
  IsRenderingInProgress = function() local r = S.rendering; S.rendering = false; return r end,
  SetCurrentRenderMode = function() return true end,
  SetRenderSettings = function(_, s) S.settings = s; return true end,
  AddRenderJob = function() return "job-1" end,
  GetRenderJobList = function() return { { JobId = "job-0", OutputFilename = "other.mov" }, { JobId = "job-1", OutputFilename = "video.mp4" } } end,
  StartRendering = function(_, id)
    assert(id == "job-1" and S.settings.SelectAllFrames)
    os.execute("cp " .. VIDEO .. " '" .. S.settings.TargetDir:gsub("'", "'\\''") .. "/video.mp4'")
    S.rendering = true
    return true
  end,
  GetRenderJobStatus = function() return { JobStatus = "完了", CompletionPercentage = S.percent } end,
}
resolve = { GetProjectManager = function() return { GetCurrentProject = function() return project end } end }
bmd = { wait = function() end }
"""


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
@unittest.skipUnless(shutil.which("luajit"), "needs luajit")
class Sent(Case):
    @classmethod
    def setUpClass(cls):
        cls.media = tempfile.mkdtemp(prefix="oncemore-resolve-")
        cls.addClassCleanup(shutil.rmtree, cls.media, True)
        cls().video(os.path.join(cls.media, "v.mp4"), seconds=6)

    def send(self, home, name="Show", markers="{}", rate="59.94 DF", width="1920", percent=100, timeline=True):
        q = json.dumps
        before = (f"NAME, MARKERS, RATE, WIDTH, PERCENT, HAS_TIMELINE, VIDEO = {q(name, ensure_ascii=False)}, {markers}, {q(rate)}, {q(width)}, {percent}, "
                  f"{str(timeline).lower()}, {q(os.path.join(self.media, 'v.mp4'))}\n")
        run = os.path.join(self.media, "run.lua")
        with open(run, "w", encoding="utf-8") as f:
            f.write(before + STAND_IN + f"dofile({q(SCRIPT)})\n")
        r = subprocess.run(["luajit", run], capture_output=True, text=True, timeout=60, env={**os.environ, "HOME": home, "DISPLAY": ""})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def home_folder(self):
        d = tempfile.mkdtemp(prefix="oncemore-home-")
        self.addCleanup(shutil.rmtree, d, True)
        return d, os.path.join(d, "Videos", "oncemore")

    def test_a_timeline_becomes_a_project(self):
        home, at = self.home_folder()
        name = "発表会 '26: 第1部/\"本番\""
        said = self.send(home, name, r"""{ [60] = { name = "花の\"ワルツ\" \\ 1", color = "Blue" }, [240] = { name = "", color = "Red" }, [180.0] = { name = "🩰 白鳥" }, [361] = { name = "past the end" }, [209] = { name = "too near" } }""")
        (folder,) = os.listdir(at)
        self.assertEqual(folder, "発表会 '26 第1部 本番")
        self.assertIn(folder, said)
        p = self.read(os.path.join(at, folder))
        self.assertEqual((p["titles"][0]["name"], p["disc"]["format"], p["disc"]["standard"]), (name, "bluray", "NTSC"))
        self.assertEqual(p["titles"][0]["chapters"], [{"time": "00:00:00.000"}, {"time": "00:00:01.001", "name": "花の\"ワルツ\" \\ 1"},
                                                      {"time": "00:00:03.003", "name": "🩰 白鳥"}, {"time": "00:00:04.004"}])
        # the engine takes it as it is
        self.cli("validate", os.path.join(at, folder))

    def test_sent_again_it_leaves_the_first_alone(self):
        home, at = self.home_folder()
        self.send(home, rate="25", width="720")
        first = os.path.join(at, "Show", "project.oncemore.json")
        self.assertEqual({k: self.read(os.path.dirname(first))["disc"][k] for k in ("format", "standard")}, {"format": "dvd", "standard": "PAL"})
        with open(first, "a", encoding="utf-8") as f:
            f.write("\n")
        was = os.stat(first).st_size
        self.send(home)
        self.assertEqual((sorted(os.listdir(at)), os.stat(first).st_size), (["Show", "Show 2"], was))
        self.assertNotIn("chapters", self.read(os.path.join(at, "Show 2"))["titles"][0])

    def test_a_render_that_stops_makes_no_project(self):
        home, at = self.home_folder()
        self.assertIn("stopped or failed", self.send(home, percent=41))
        self.assertFalse(os.path.exists(os.path.join(at, "Show", "project.oncemore.json")))
        self.assertIn("Open the timeline", self.send(home, timeline=False))


class InTheMenu(Case):
    def test_put_there_brought_up_to_date_and_taken_out(self):
        home = self.home()["HOME"]
        folder = self.folder({"version": 1, "disc": {"label": "X", "standard": "NTSC", "aspect": "16:9"}, "titles": []})
        with mock.patch.dict(os.environ, {"HOME": home}):  # (the engine's alone: the browser is looked for in the real one)
            server = self.serve(folder)
        with self.page(server, "ja-JP", (1400, 900)) as page:
            page.evaluate("runCommand('resolve_menu')")
            page.wait_for_selector("#rm-put")
            self.assertEqual(over(page, ".modal-card"), [])
            self.assertTrue(server.call("/api/resolve_menu", "POST", {})[1]["path"].startswith(home + os.sep))
            page.click("#rm-put")
            page.wait_for_selector("#rm-ok")
            if os.environ.get("RM_SHOT"):
                page.screenshot(path=os.environ["RM_SHOT"])
            ask = lambda **body: server.call("/api/resolve_menu", "POST", body)[1]
            path = ask()["path"]
            with open(path, "rb") as f, open(SCRIPT, "rb") as mine:
                self.assertEqual(f.read(), mine.read())
            self.assertEqual(os.listdir(os.path.dirname(path)), ["oncemore.lua"])
            with open(path, "a", encoding="utf-8") as f:
                f.write("-- older")
            self.assertEqual(ask()["state"], "other")
            self.assertEqual(ask(put=True)["state"], "there")
            page.click("#rm-off")
            page.wait_for_selector("#rm-put")
            self.assertFalse(os.path.exists(path))
            self.assertEqual(ask(put=False)["state"], "none")


if __name__ == "__main__":
    unittest.main()
