"""What an audit found still open in 1.6.6 (DECISIONS §198): the encode cache
kept to a limit, a failed build's work folder removed, a refused template
import that copies nothing, links to a chapter menu's later pages kept on
import, the running job named, the web version with --keep-work, and a
failure named after its cause (a full disk, a file not there, a library, a
burn) rather than after ffmpeg."""

import errno
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

from oncemore import build, burn, encode, projecttemplates as PT, settings, tools, web
from oncemore import silencechapters as sc
from oncemore.cli import main as cli
from oncemore.errors import OncemoreError, ToolFailedError
from oncemore.project import PROJECT_FILENAME

from .helpers import have, json_lines, run_cli, small_image
from .test_gui import GuiServer
from .test_project_templates import Base as TemplateBase, recital, write

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-167-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"ONCEMORE_CONFIG": os.path.join(self.tmp, "config")})
        env.start()
        self.addCleanup(env.stop)
        for k in ("ONCEMORE_CACHE", "ONCEMORE_CACHE_LIMIT"):
            os.environ.pop(k, None)


def entry(store, name, size, age):
    """A cache entry `name`.mpg of `size` bytes, last used `age` s ago."""
    os.makedirs(store, exist_ok=True)
    path = os.path.join(store, name + ".mpg")
    with open(path, "wb") as f:
        f.write(b"\0" * size)
    t = time.time() - age
    os.utime(path, (t, t))
    return path


def dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


# -- 1. the encode cache's limit ---------------------------------------------------
class TestCacheLimit(Temp):
    def test_limit_setting(self):
        self.assertEqual(settings.cache_limit_gb(), 50)
        self.assertEqual(settings.cache_limit_bytes(), 50 * 10**9)
        settings.set_cache_limit(20)
        self.assertEqual(settings.cache_limit_gb(), 20)
        settings.set_cache_limit(0)
        self.assertIsNone(settings.cache_limit_bytes())          # (0: no limit)
        for bad in (-1, 0.5, "x", True, float("inf")):   # (10**6 is taken since §316)
            with self.assertRaises(ValueError):
                settings.set_cache_limit(bad)
        with mock.patch.dict(os.environ, {"ONCEMORE_CACHE_LIMIT": "7"}):
            self.assertEqual(settings.cache_limit_gb(), 7)       # (the environment wins)
        settings.set_cache_limit(None)
        self.assertEqual(settings.cache_limit_gb(), 50)
        self.assertNotIn("cache_limit_gb", settings.load())

    def test_prune_oldest_first_never_one_kept(self):
        store = os.path.join(self.tmp, "encode")
        for name, age in (("a", 400), ("b", 300), ("c", 200), ("d", 100)):
            entry(store, name, 1000, age)
        n, size = build.prune_cache(store, 2500, keep={"a.mpg"})
        self.assertEqual((n, size), (2, 2000))
        self.assertEqual(sorted(os.listdir(store)), ["a.mpg", "d.mpg"])
        self.assertEqual(build.prune_cache(store, None), (0, 0))

    def test_a_job_prunes_when_it_ends_keeping_what_it_used(self):
        store = os.path.join(self.tmp, "encode")
        entry(store, "old1", 1000, 900)
        entry(store, "old2", 1000, 800)
        used = entry(store, "used", 1000, 1000)                  # (oldest, but used now)
        src = os.path.join(self.tmp, "new.mpg")
        with open(src, "wb") as f:
            f.write(b"\1" * 1000)
        rep = mock.Mock()
        with mock.patch.object(settings, "cache_limit_bytes", return_value=2000), \
                mock.patch.object(settings, "cache_limit_gb", return_value=2e-6):
            with build.cache_job(store, rep):
                self.assertTrue(build._cache_get(store, "used", os.path.join(self.tmp, "o")))
                build._cache_put(store, "new", src)
                # (nothing is removed while the job runs)
                self.assertEqual(len(build.cache_entries(store)), 4)
                self.assertEqual(len(os.listdir(os.path.join(store, build.RUNNING_DIR))), 1)
            self.assertEqual(sorted(os.listdir(store)), [build.RUNNING_DIR, "new.mpg",
                                                         "used.mpg"])
        self.assertTrue(os.path.isfile(used))
        self.assertEqual(os.listdir(os.path.join(store, build.RUNNING_DIR)), [])
        self.assertIn("Encode cache: removed 2 entries", rep.info.call_args[0][0])

    def test_not_while_another_job_runs(self):
        """Another job (here or in another process) may be about to read an
        entry: the cache is pruned only by the last job to end. A mark left
        by a process that is gone does not count."""
        store = os.path.join(self.tmp, "encode")
        for k in range(4):
            entry(store, f"e{k}", 1000, 100 * (4 - k))
        running = os.path.join(store, build.RUNNING_DIR)
        os.makedirs(running)
        # (alive: a job of this process, which holds its mark; DECISIONS §206)
        other = os.path.join(running, f"{os.getpid()}-1-999999")
        open(other, "w").close()
        build._OWN_MARKS.add(os.path.basename(other))
        self.addCleanup(build._OWN_MARKS.discard, os.path.basename(other))
        with mock.patch.object(settings, "cache_limit_bytes", return_value=1500):
            with build.cache_job(store):
                pass
            self.assertEqual(len(build.cache_entries(store)), 4)
            os.remove(other)
            open(os.path.join(running, f"{dead_pid()}-1-1"), "w").close()
            with build.cache_job(store):
                pass
        self.assertEqual(sorted(n for n, _, _ in build.cache_entries(store)), ["e3.mpg"])
        self.assertEqual(os.listdir(running), [])                      # (the stale mark too)

    def test_cli_cache(self):
        os.makedirs(os.path.join(self.tmp, "p"))
        with open(os.path.join(self.tmp, "p", PROJECT_FILENAME), "w") as f:
            f.write("{}")
        entry(os.path.join(self.tmp, "p", ".oncemore-cache", "encode"), "x", 4096, 0)
        env = {"ONCEMORE_CONFIG": os.path.join(self.tmp, "config")}
        rc, out, err = run_cli("--json", "cache", os.path.join(self.tmp, "p"), env=env)
        self.assertEqual(rc, 0, err)
        r = json_lines(out)[-1]
        self.assertEqual((r["entries"], r["bytes"], r["limit_gb"]), (1, 4096, 50))
        rc, out, err = run_cli("cache", "--limit", "12", env=env)
        self.assertEqual(rc, 0, err)
        self.assertIn("Limit: 12 GB per project", out)
        self.assertEqual(settings.load()["cache_limit_gb"], 12)
        rc, out, err = run_cli("cache", "--limit", "0.2", env=env)
        self.assertNotEqual(rc, 0)
        self.assertIn("from 1", err)
        rc, out, err = run_cli("cache", os.path.join(self.tmp, "p"), "--clear", env=env)
        self.assertEqual(rc, 0, err)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "p", ".oncemore-cache")))

    def test_settings_api(self):
        proj = os.path.join(self.tmp, "proj")
        os.makedirs(proj)
        entry(os.path.join(proj, ".oncemore-cache", "encode"), "x", 3000, 0)
        s = GuiServer(proj)
        self.addCleanup(s.close)
        code, r = s.call("/api/settings")
        self.assertEqual((code, r["cache_limit_gb"], r["cache_limit_default_gb"],
                          r["encode_cache_bytes"]), (200, 50, 50, 3000))
        code, r = s.call("/api/settings", "PUT", {"cache_limit_gb": 30})
        self.assertEqual((code, r["cache_limit_gb"]), (200, 30))
        self.assertEqual(s.call("/api/settings", "PUT", {"cache_limit_gb": "lots"})[0], 400)
        code, r = s.call("/api/settings", "PUT", {"cache_limit_gb": None})
        self.assertEqual(r["cache_limit_gb"], 50)


# -- 2. a failed build leaves no work folder ----------------------------------------
class TestFailedBuildTidies(Temp):
    def setUp(self):
        super().setUp()
        self.iso = os.path.join(self.tmp, "out", "MY.iso")
        self.bdir = os.path.join(self.tmp, "out", ".MY.oncemore-build")
        self.part = os.path.join(self.tmp, "out", ".MY.part.iso")
        self.project = mock.Mock()
        self.project.disc.target = "DVD5"
        self.project.disc.bluray_target = "BD25"
        self.project.base_dir = self.tmp
        self.project.path, self.project.files, self.project.disc.rom_files = os.path.join(self.tmp, "p.json"), [], []
        for p in (mock.patch.object(tools, "require"),):
            p.start()
            self.addCleanup(p.stop)

    def failing_build(self, **kw):
        """A build that writes into its folder and a log, then fails."""
        def run(project, out_dir, reporter, work=None, **_):
            os.makedirs(os.path.join(work, "logs"), exist_ok=True)
            os.makedirs(out_dir, exist_ok=True)
            log = os.path.join(work, "logs", "title-a.log")
            with open(log, "w") as f:
                f.write("what ffmpeg said")
            with open(os.path.join(out_dir, "VTS_01_1.VOB"), "wb") as f:
                f.write(b"\0" * 2048)
            raise ToolFailedError("ffmpeg (title 'a') failed (exit 1)", details={"log": log})
        return run

    def test_dvd_image(self):
        with mock.patch.object(build, "build", self.failing_build()), \
                self.assertRaises(ToolFailedError) as cm:
            build.build_iso(self.project, self.iso, mock.Mock())
        self.assertFalse(os.path.exists(self.bdir))
        log = cm.exception.details["log"]            # (the log the error names is kept)
        self.assertFalse(log.startswith(self.bdir))
        with open(log) as f:
            self.assertEqual(f.read(), "what ffmpeg said")
        # --keep-work: kept, as on success
        with mock.patch.object(build, "build", self.failing_build()), \
                self.assertRaises(ToolFailedError):
            build.build_iso(self.project, self.iso, mock.Mock(), keep_work=True)
        self.assertTrue(os.path.isfile(os.path.join(self.bdir, "disc", "VTS_01_1.VOB")))

    def test_image_writer_fails(self):
        def make_iso(src, part, *a, **kw):
            with open(part, "wb") as f:
                f.write(b"half")
            raise ToolFailedError("xorriso failed (exit 1)")
        with mock.patch.object(build, "build", return_value={"warnings": []}), \
                mock.patch.object(build.iso, "make_iso", make_iso), \
                self.assertRaises(ToolFailedError):
            os.makedirs(os.path.join(self.bdir, "disc"))
            build.build_iso(self.project, self.iso, mock.Mock())
        self.assertFalse(os.path.exists(self.bdir))
        self.assertFalse(os.path.exists(self.part))

    def test_bluray_image(self):
        with mock.patch.object(build, "build_bluray", self.failing_build()), \
                self.assertRaises(ToolFailedError):
            build.build_bluray_iso(self.project, self.iso, mock.Mock())
        self.assertFalse(os.path.exists(self.bdir))

    def test_stale_ones_of_a_crash_removed(self):
        os.makedirs(os.path.join(self.bdir, "disc", "VIDEO_TS"))
        write(os.path.join(self.bdir, "disc", "VIDEO_TS", "OLD.VOB"))
        write(self.part, b"cut off")
        seen = {}

        def run(project, out_dir, reporter, work=None, **_):
            seen["old"] = os.path.exists(os.path.join(out_dir, "VIDEO_TS", "OLD.VOB"))
            seen["part"] = os.path.exists(self.part)
            raise OncemoreError("stop here")
        with mock.patch.object(build, "build", run), self.assertRaises(OncemoreError):
            build.build_iso(self.project, self.iso, mock.Mock(), keep_work=True)
        self.assertEqual(seen, {"old": False, "part": False})

    def test_folder_build(self):
        out = os.path.join(self.tmp, "folder")
        with mock.patch.object(build, "_build", side_effect=OncemoreError("no")), \
                mock.patch.object(build, "cache_job"), self.assertRaises(OncemoreError):
            build.build(self.project, out, mock.Mock())
        self.assertFalse(os.path.exists(os.path.join(out, ".work")))

    def test_web_build(self):
        out = os.path.join(self.tmp, "web")

        def run(project, stage, *a):
            write(os.path.join(stage, "titles", "a.mp4"))
            raise OncemoreError("no")
        with mock.patch.object(web, "_build_web", run), self.assertRaises(OncemoreError):
            web.build_web(self.project, out, mock.Mock())
        self.assertEqual([n for n in os.listdir(self.tmp) if "web" in n], [])   # (no .web.part)


# -- 3, 4. template import ------------------------------------------------------------
class TestTemplateImport(TemplateBase):
    def paged(self):
        """The recital, its chapter menu two to a page (two pages), the top
        menu's SCENES button and the show's Menu key on the second page."""
        self.data["titles"][1]["auto_chapter_menu"]["chapters_per_page"] = 2
        self.data["titles"][1]["remote_menu"] = "scenes_2"
        self.data["menus"][0]["buttons"][1]["action"] = "menu:scenes_2"
        tid = PT.save(self.data, "Recital", self.a)
        c = os.path.join(self.tmp, "c")
        write(os.path.join(c, "media", "show.mp4"), b"this year")
        data = {"version": 1, "disc": {"label": "MINE", "standard": "NTSC", "aspect": "16:9"},
                "titles": [{"id": "show", "source": "media/show.mp4", "chapters": [0, 10, 20],
                            "auto_chapter_menu": {"id": "scenes", "chapters_per_page": 2}}],
                "menus": []}
        return tid, c, data

    def test_links_to_later_pages_kept(self):
        tid, c, data = self.paged()
        out, rep = PT.import_parts(tid, data, c, menus=True, titles=True, write=False)
        top = next(m for m in out["menus"] if m["id"] == "top")
        self.assertEqual(top["buttons"][1]["action"], "menu:scenes_2")
        self.assertEqual(out["titles"][0]["remote_menu"], "scenes_2")
        self.assertNotIn("remote_menu", [x.get("key") for x in rep["skipped"]])
        # a page the result does not have is still not taken
        data["titles"][0]["chapters"] = [0, 10]                        # (one page)
        out, rep = PT.import_parts(tid, data, c, menus=True, titles=True, write=False)
        top = next(m for m in out["menus"] if m["id"] == "top")
        self.assertEqual(top["buttons"][1]["action"], "stop")
        self.assertIn("remote_menu", [x.get("key") for x in rep["skipped"]])

    def test_refused_import_copies_nothing(self):
        tid = PT.save(self.data, "Recital", self.a)
        c = os.path.join(self.tmp, "c")
        write(os.path.join(c, "media", "show.mp4"), b"this year")
        write(os.path.join(c, "media", "top.png"), b"another picture")
        # (a project the import cannot make valid: two titles of one id)
        bad = {"version": 1, "disc": {"label": "MINE", "standard": "NTSC", "aspect": "16:9"},
               "titles": [{"id": "show", "source": "media/show.mp4"},
                          {"id": "show", "source": "media/show.mp4"}]}
        with open(os.path.join(c, PROJECT_FILENAME), "w") as f:
            json.dump(bad, f)
        before = sorted(os.listdir(os.path.join(c, "media")))
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli(["template", "import", c, tid, "--disc", "--json"])
        self.assertNotEqual(code, 0)
        self.assertEqual(sorted(os.listdir(os.path.join(c, "media"))), before)
        with open(os.path.join(c, PROJECT_FILENAME)) as f:
            self.assertEqual(json.load(f), bad)
        # (a good one still copies its files)
        good = dict(bad, titles=bad["titles"][:1])
        with open(os.path.join(c, PROJECT_FILENAME), "w") as f:
            json.dump(good, f)
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(cli(["template", "import", c, tid, "--json"]), 0, buf.getvalue())
        self.assertIn("top_2.png", os.listdir(os.path.join(c, "media")))


# -- 5. the running job named; the burn hint's words ----------------------------------
class TestBusy(Temp):
    def test_running_job_named(self):
        proj = os.path.join(self.tmp, "proj")
        os.makedirs(proj)
        s = GuiServer(proj)
        self.addCleanup(s.close)
        for kind, code, words in (("transcode", "busy_transcode", "a transcode is already running"),
                                  ("burn_image", "busy_burn", "a burn is already running"),
                                  ("disc", "busy_build_burn", "a build and burn is already running"),
                                  ("iso", "busy", "a build is already running")):
            gate = threading.Event()
            job = s.app.start_job(kind, lambda p, rep: gate.wait(30), project=False)
            with self.assertRaises(OncemoreError) as cm:
                s.app.start_job("folder", lambda p, rep: None, project=False)
            self.assertEqual((cm.exception.code, cm.exception.message), (code, words))
            gate.set()
            job.thread.join(30)

    def test_burn_hint_says_where_the_output_is(self):
        """The command line prints the writer's output before the hint."""
        self.assertEqual(burn.failure_hint("nobody knows")[1],
                         "Try another blank disc, at a lower speed; the writer's output is above.")
        self.assertIn("the full log is at /x/burn.log", burn.failure_hint("?", "/x/burn.log")[1])


# -- 6. the web version with --keep-work ----------------------------------------------
@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestWebKeepWork(Temp):
    def test_keep_work(self):
        rc, _, err = run_cli("init", "s", cwd=self.tmp)
        self.assertEqual(rc, 0, err)
        rc, out, err = run_cli("--json", "build", "s", "--format", "web", "--keep-work", "--fast",
                               "-o", "w", cwd=self.tmp)
        self.assertEqual(rc, 0, err[-3000:])
        work = os.path.join(self.tmp, "w", ".work")
        self.assertTrue(os.path.isdir(work))
        for root, _, files in os.walk(work):
            for f in files:                      # (every link in it leads somewhere)
                self.assertTrue(os.path.exists(os.path.join(root, f)), os.path.join(root, f))


# -- 7. a failure named after its cause -------------------------------------------------
class TestCauses(unittest.TestCase):
    def test_tool_output(self):
        full = tools.failed("ffmpeg (title 'a')", "failed (exit 1)",
                            "frame=  10\nav_interleaved_write_frame(): No space left on device\n")
        self.assertEqual((full.code, full.message),
                         ("disk_full", "the disk is full: ffmpeg (title 'a') could not write its "
                                       "output"))
        gone = tools.failed("ffmpeg (title 'a')", "failed (exit 1)",
                            "[in#0 @ 0x1] Error opening input: No such file or directory\n"
                            "Error opening input file /m/gone.mp4.\n"
                            "Error opening input files: No such file or directory\n")
        self.assertEqual((gone.code, gone.params["path"]), ("file_missing", "/m/gone.mp4"))
        self.assertNotIn("ffmpeg failed", gone.message)
        old = tools.failed("ffmpeg", "failed (exit 1)", "/m/gone.mp4: No such file or directory\n")
        self.assertEqual(old.params["path"], "/m/gone.mp4")
        other = tools.failed("ffmpeg", "failed (exit 1)", "Invalid data found")
        self.assertEqual((other.code, other.message), ("tool_failed", "ffmpeg failed (exit 1)"))

    @unittest.skipUnless(have("ffmpeg"), "needs ffmpeg")
    def test_ffmpeg_on_a_missing_file(self):
        d = tempfile.mkdtemp(prefix="oncemore-167-ff-")
        self.addCleanup(shutil.rmtree, d, True)
        with self.assertRaises(ToolFailedError) as cm:
            encode.run_ffmpeg(["-i", os.path.join(d, "gone.mp4"), "-f", "null", "-"], 1.0,
                              os.path.join(d, "logs", "x.log"), what="ffmpeg (title 'a')")
        self.assertEqual(cm.exception.code, "file_missing")
        self.assertEqual(cm.exception.params["path"], os.path.join(d, "gone.mp4"))

    def test_os_errors(self):
        e = tools.os_failure(OSError(errno.ENOSPC, "No space left on device", "/o/x.VOB"))
        self.assertEqual(e.code, "disk_full")
        e = tools.os_failure(FileNotFoundError(errno.ENOENT, "No such file", "/a.png"))
        self.assertEqual((e.code, e.params["path"]), ("file_missing", "/a.png"))
        e = tools.os_failure(FileNotFoundError(errno.ENOENT, "No such file", "/no-such-folder/a.png"))
        self.assertEqual((e.code, e.params["path"]), ("folder_missing", "/no-such-folder"))
        self.assertIsNone(tools.os_failure(OSError(errno.EIO, "I/O error")))

    def test_library_and_burn_codes(self):
        from oncemore import discimage
        from oncemore._vendor.udfkit.errors import UdfError
        with self.assertRaises(OncemoreError) as cm, discimage._as_oncemore():
            raise UdfError("the tree is too deep")
        self.assertEqual((cm.exception.code, cm.exception.params["library"]),
                         ("library_failed", "udfkit"))
        d = tempfile.mkdtemp(prefix="oncemore-167-burn-")
        self.addCleanup(shutil.rmtree, d, True)
        iso = small_image(os.path.join(d, "x.iso"))
        fail = tools.failed("burning the disc", "failed (exit 1)", "The device is busy")
        with mock.patch.object(burn, "command", return_value=["burner"]), \
                mock.patch.object(burn, "check_size"), \
                mock.patch.object(tools, "run", side_effect=fail), \
                self.assertRaises(ToolFailedError) as cm:
            burn.burn(iso, mock.Mock(), layer_break=None)
        self.assertEqual((cm.exception.code, cm.exception.params), ("burn_failed",
                                                                    {"problem": "busy"}))
        self.assertEqual(cm.exception.message, "burning the disc failed (exit 1)")

    def test_app_job_names_the_cause(self):
        d = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-167-job-"))
        self.addCleanup(shutil.rmtree, d, True)
        s = GuiServer(d)
        self.addCleanup(s.close)

        def full(p, rep):
            raise OSError(errno.ENOSPC, "No space left on device", "/o/VTS_01_1.VOB")
        job = s.app.start_job("iso", full, project=False)
        job.thread.join(30)
        err = [e for e in job.reporter.events if e["event"] == "error"][0]
        self.assertEqual(err["code"], "disk_full")
        self.assertNotIn("internal error", err["message"])


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestBuildPageWords(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-167-page-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def fail_with(self, page, error):
        with mock.patch.object(build, "build_iso", side_effect=error):
            page.click("[data-lt=build]")
            page.click("#start")
            page.wait_for_selector(".result-err", timeout=120000)
            return (page.inner_text("#build-error-head"), page.inner_text("#build-error"),
                    page.inner_text("#build-error-hint") if page.locator("#build-error-hint").count()
                    else "")

    def test_causes_named(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            for locale in ("en-US", "ja-JP"):
                page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("dialog", lambda d: d.accept())
                page.goto(f"{self.s.base}/#token={self.s.app.token}")
                page.locator("#st-issues").wait_for(timeout=120000)
                head, text, hint = self.fail_with(page, tools.failed(
                    "ffmpeg (title 'a')", "failed (exit 1)", "x: No space left on device"))
                said = {"en-US": ("the disk is full", "Make room on the disk"),
                        "ja-JP": ("ディスクの空きがありません", "ディスクの空きを作って")}[locale]
                self.assertIn(said[0], text)
                self.assertIn(said[1], hint)
                self.assertNotIn("ffmpeg failed", text)
                page.reload()
                page.locator("#st-issues").wait_for(timeout=120000)
                err = ToolFailedError("burning the disc failed (exit 1)", hint="h",
                                      details={"problem": "no_blank"}, code="burn_failed",
                                      params={"problem": "no_blank"})
                head, text, hint = self.fail_with(page, err)
                self.assertIn({"en-US": "Burning failed", "ja-JP": "書き込みに失敗しました"}[locale],
                              head)
                self.assertIn({"en-US": "Insert a new blank disc", "ja-JP": "空の"}[locale], hint)
                self.assertEqual(errors, [])
                page.close()
            browser.close()


if __name__ == "__main__":
    unittest.main()
