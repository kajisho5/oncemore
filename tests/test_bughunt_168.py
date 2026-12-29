"""What the bug hunt on 1.6.7 found (DECISIONS §206): an ONCEMORE_CACHE_LIMIT
that is not a limit, a stale mark that names this process's own id, builds
in an output folder inside the project listed as its media, menus from the
built-in templates (Japanese names, title-safe), and copied sound that kept
the settings it cannot have."""

import copy
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from oncemore import build, settings, templates
from oncemore.project import build_project

from .helpers import have
from .test_gui import GuiServer
from .helpers import json_lines, run_cli

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-168-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"ONCEMORE_CONFIG": os.path.join(self.tmp, "config")})
        env.start()
        self.addCleanup(env.stop)
        for k in ("ONCEMORE_CACHE", "ONCEMORE_CACHE_LIMIT"):
            os.environ.pop(k, None)


class TestCacheLimitFromTheEnvironment(Temp):
    def test_a_value_that_is_not_a_limit_is_not_used_and_said(self):
        settings.set_cache_limit(20)
        for bad in ("abc", "-1", "0.5", "50GB", "nan"):
            with mock.patch.dict(os.environ, {"ONCEMORE_CACHE_LIMIT": bad}):
                self.assertEqual(settings.cache_limit_env(), (None, bad))
                self.assertEqual(settings.cache_limit_gb(), 20)
        with mock.patch.dict(os.environ, {"ONCEMORE_CACHE_LIMIT": "7"}):
            self.assertEqual(settings.cache_limit_env(), (7, None))
        with mock.patch.dict(os.environ, {"ONCEMORE_CACHE_LIMIT": ""}):
            self.assertEqual(settings.cache_limit_env(), (None, None))

    def test_cli_and_app(self):
        env = {"ONCEMORE_CONFIG": os.path.join(self.tmp, "config"), "ONCEMORE_CACHE_LIMIT": "abc"}
        rc, out, err = run_cli("--json", "cache", env=env)
        self.assertEqual(rc, 0, err)
        lines = json_lines(out)
        self.assertFalse(lines[-1]["env"])                  # (1.6.7: true, and 50 GB used)
        self.assertTrue(any("ONCEMORE_CACHE_LIMIT='abc'" in json.dumps(x, ensure_ascii=False)
                            for x in lines[:-1]), lines)
        os.makedirs(os.path.join(self.tmp, "p"))
        # (a server for each: the Rust engine, a program of its own, has the
        # environment it was started with; §440)
        def settings_with(limit):
            with mock.patch.dict(os.environ, {"ONCEMORE_CACHE_LIMIT": limit}):
                s = GuiServer(os.path.join(self.tmp, "p"))
                try:
                    return s.call("/api/settings")[1]
                finally:
                    s.close()
        self.assertFalse(settings_with("abc")["cache_limit_env"])    # (the field is not held)
        r = settings_with("9")
        self.assertTrue(r["cache_limit_env"])
        self.assertEqual(r["cache_limit_gb"], 9)


class TestMarksOfThisProcessId(Temp):
    """A mark with this process's id that this process does not hold was left
    by an earlier process given the same id (a container's process 1)."""

    def test_image_lock(self):
        out = os.path.join(self.tmp, "disc.iso")
        lock = os.path.join(self.tmp, ".disc.oncemore-lock")
        with open(lock, "w") as f:
            f.write(str(os.getpid()))
        with build._ImageLock(out) as got:
            self.assertTrue(got.mine)
            # (held now: a second build here is refused)
            with self.assertRaises(build.OncemoreError) as e:
                build._ImageLock(out).__enter__()
            self.assertEqual(e.exception.code, "image_busy")
        self.assertFalse(os.path.exists(lock))

    def test_cache_mark(self):
        store = os.path.join(self.tmp, "encode")
        os.makedirs(os.path.join(store, build.RUNNING_DIR))
        for k in range(3):
            with open(os.path.join(store, f"e{k}.mpg"), "wb") as f:
                f.write(b"\0" * 1000)
            os.utime(os.path.join(store, f"e{k}.mpg"), (1000 + k, 1000 + k))
        stale = os.path.join(store, build.RUNNING_DIR, f"{os.getpid()}-1-123456789")
        open(stale, "w").close()
        with mock.patch.object(settings, "cache_limit_bytes", return_value=1500):
            with build.cache_job(store):
                pass
        self.assertEqual(sorted(n for n, _, _ in build.cache_entries(store)), ["e2.mpg"])
        self.assertFalse(os.path.exists(stale))


class TestOutputFolderInTheProject(Temp):
    def test_builds_are_not_media(self):
        d = os.path.join(self.tmp, "p")
        s = GuiServer(d if os.path.isdir(d) else (os.makedirs(d) or d))
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {"sample": True})
        path = os.path.join(d, "project.oncemore.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["disc"]["output_folder"] = "renders"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.makedirs(os.path.join(d, "renders", "SHOW_mp4"))
        for name in ("renders/SHOW_mp4/t1.mp4", "media/mine.mp4"):
            with open(os.path.join(d, name), "wb") as f:
                f.write(b"\0" * 10)
        paths = [m["path"] for m in s.app.media()]
        self.assertIn("media/mine.mp4", paths)
        self.assertNotIn("renders/SHOW_mp4/t1.mp4", paths)
        # File > Save as: the copy is the project, not its builds
        dest = os.path.join(self.tmp, "copy")
        code, r = s.call("/api/save_as", "POST", {"path": dest})
        self.assertEqual(code, 200, r)
        self.assertTrue(os.path.isfile(os.path.join(dest, "media", "mine.mp4")))
        self.assertFalse(os.path.exists(os.path.join(dest, "renders")))


@unittest.skipUnless(have("ffmpeg"), "needs ffmpeg (drawtext)")
class TestMenuTemplates(Temp):
    """Every built-in template, with Japanese and long names, on NTSC and
    PAL, 16:9 and 4:3: a valid menu, no buttons overlapping, nothing past
    title-safe (the check of §197 warned about every menu made from one)."""

    NAMES = {"ja": [f"0{i} さくら組 ダンス部 発表" for i in range(1, 8)],
             "en": [f"A rather long title name {i}" for i in range(1, 8)],
             "mix": ["ＷＩＤＥ　ＬＥＴＴＥＲＳ全角", "Ok", "運動会", "x" * 30, "ガギグゲゴザジズゼゾ", "B", "C"]}

    # (the disc's label is the heading, at the size the template gives it)
    LABEL = {"ja": "秋の発表会 2026", "en": "SPRING RECITAL 2026", "mix": "運動会"}

    def test_templates(self):
        src = os.path.join(self.tmp, "a.mp4")
        open(src, "wb").close()
        bad = []
        for key, names in self.NAMES.items():
            for n in (1, 3, 7):
                for std in ("NTSC", "PAL"):
                    for aspect in ("16:9", "4:3"):
                        for tpl in templates.TEMPLATES:
                            p = {"version": 1, "disc": {"label": self.LABEL[key], "standard": std,
                                                        "aspect": aspect, "first_play": "menu:main"},
                                 "titles": [{"id": f"t{i}", "name": names[i], "source": "a.mp4",
                                             "chapters": [0, 1, 2]} for i in range(n)]}
                            p["titles"][0]["auto_chapter_menu"] = True
                            if n > 2:
                                p["playlists"] = [{"id": "pl", "name": "総集編 ハイライト",
                                                   "items": ["t0", "t1"]}]
                            p["menus"] = [templates.make_menu(tpl, copy.deepcopy(p), "main")]
                            where = (key, n, std, aspect, tpl)
                            try:
                                proj = build_project(p, os.path.join(self.tmp, "project.oncemore.json"),
                                                     check_files=False)
                            except Exception as e:      # (1.6.7: ids such as "フラッシュ")
                                bad.append((where, getattr(e, "issues", e)))
                                continue
                            issues, warnings = build.menu_checks(proj)
                            warnings = [w for w in warnings if "menu 'main'" in w]
                            if issues or warnings:
                                bad.append((where, [i["message"] for i in issues], warnings))
        self.maxDiff = None
        self.assertEqual(bad, [])

    def test_ascii_labels_cut_as_before(self):
        def before(label, width, size):
            n = max(3, int(width / (size * 0.62)))
            return label if len(label) <= n else label[:n - 3].rstrip() + "..."
        for width in (88, 96, 120, 290):
            for size in (16, 22, 30):
                for k in range(1, 40):
                    label = "A RATHER LONG TITLE NAME 12345 XYZ"[:k]
                    self.assertEqual(templates._fit(label, width, size), before(label, width, size))
        self.assertEqual(templates._fit("さくら組ダンス部", 96, 22), "さく...")


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestCopiedSoundInTheApp(unittest.TestCase):
    def test_passthrough_drops_what_copied_sound_cannot_have(self):
        d = tempfile.mkdtemp(prefix="oncemore-168-gui-")
        self.addCleanup(shutil.rmtree, d, True)
        s = GuiServer(d)
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {"sample": True})
        path = os.path.join(d, "project.oncemore.json")

        def project():
            with open(path, encoding="utf-8") as f:
                return json.load(f)

        def until(page, test, what):
            for _ in range(150):
                if test(project()):
                    return
                page.wait_for_timeout(100)
            raise AssertionError(f"{what}: {json.dumps(project()['titles'][0])}")
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{s.base}/#token={s.app.token}")
            page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
            page.locator("#ti-delay").wait_for()
            page.fill("#ti-delay", "500")
            page.press("#ti-delay", "Tab")
            page.select_option("#ti-loud", "-23")
            until(page, lambda x: x["titles"][0]["audio"].get("loudness") == -23, "set")
            questions = []
            page.once("dialog", lambda d: (questions.append(d.message), d.accept()))
            page.check("#inspector input[data-k='audio.passthrough']")
            self.assertIn("音声コピー", questions[0])
            until(page, lambda x: x["titles"][0].get("audio", {}).get("passthrough"), "passthrough")
            audio = project()["titles"][0]["audio"]
            self.assertNotIn("delay_ms", audio)
            self.assertNotIn("loudness", audio)
            self.assertTrue(s.app.check(project())["valid"])
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
