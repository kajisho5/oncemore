"""Built-in project presets (DECISIONS §218): File > New project and
`oncemore new --preset` start a project from a preset that comes with
oncemore (a recital, a wedding, a concert with LPCM sound on a Blu-ray or a
DVD, home movies): its settings and menus, its titles empty slots. Every
preset validates and builds once a recording is in its slots."""

import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from oncemore import presets
from oncemore.cli import main as cli
from oncemore.errors import OncemoreError, ProjectError
from oncemore.project import PROJECT_FILENAME, build_project

from .helpers import have
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

IDS = ["recital-dvd", "wedding-bluray", "concert-hifi-bluray", "concert-hifi-dvd", "home-movies"]


def run_cli(*args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cli(list(args) + ["--json"])
    lines = [json.loads(x) for x in buf.getvalue().splitlines() if x.strip()]
    return code, lines[-1]


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-presets-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        # (the person's own templates are elsewhere, and stay apart from the presets)
        env = mock.patch.dict(os.environ, {"ONCEMORE_TEMPLATES": os.path.join(self.tmp, "lib")})
        env.start()
        self.addCleanup(env.stop)


class TestPresets(Base):
    def test_the_presets(self):
        items = presets.list_presets()
        self.assertEqual([x["id"] for x in items], IDS)
        for x in items:
            for k in ("name", "description"):
                self.assertTrue(x[k]["en"].strip() and x[k]["ja"].strip(), (x["id"], k))
            self.assertTrue(x["builtin"])
            self.assertTrue(x["titles"])
        self.assertEqual({x["id"]: x["format"] for x in items},
                         {"recital-dvd": "dvd", "wedding-bluray": "bluray",
                          "concert-hifi-bluray": "bluray", "concert-hifi-dvd": "dvd",
                          "home-movies": "dvd"})
        self.assertEqual(presets.list_presets("ja")[0]["name"], "発表会・舞台（DVD）")

    def test_each_is_a_valid_project_of_slots(self):
        for pid in IDS:
            data = presets.project(pid)
            path = os.path.join(self.tmp, pid, PROJECT_FILENAME)
            # the schema and the links hold; only the slots are said
            p = build_project(data, path, check_files=False)
            self.assertEqual(p.warnings, [f"title '{t['id']}' has no recording yet: add its video"
                                          for t in data["titles"]], pid)
            with self.assertRaises(ProjectError):
                build_project(data, path, check_files=True)
            # settings only: no file named anywhere
            self.assertNotIn("media/", json.dumps(data), pid)

    def test_the_high_fidelity_presets_are_lpcm(self):
        for pid, fmt in (("concert-hifi-bluray", "bluray"), ("concert-hifi-dvd", "dvd")):
            data = presets.project(pid)
            self.assertEqual(data["disc"].get("format", "dvd"), fmt)
            # (24 bits on both discs: §216, and a DVD's since §222)
            self.assertEqual(data["titles"][0]["audio"],
                             {"codec": "lpcm", "channels": 2, "lpcm_bits": 24})
            name = presets.list_presets("en")[IDS.index(pid)]["name"]
            self.assertIn("LPCM 24-bit 48 kHz", name)
            self.assertIn("LPCM 24 ビット 48 kHz", presets.list_presets("ja")[IDS.index(pid)]["name"])
            self.assertNotIn("dither", json.dumps(data))

    def test_new_replaces_label_standard_aspect(self):
        d = os.path.join(self.tmp, "new")
        res = presets.new("recital-dvd", d, label="春の発表会", standard="PAL", aspect="4:3")
        self.assertEqual(res["slots"], ["show"])
        disc = read(res["project"])["disc"]
        self.assertEqual((disc["label"], disc["standard"], disc["aspect"]),
                         ("春の発表会", "PAL", "4:3"))
        self.assertTrue(os.path.isdir(os.path.join(d, "media")))
        with self.assertRaises(OncemoreError):
            presets.new("recital-dvd", d)                  # a project there already
        with self.assertRaises(OncemoreError) as cm:
            presets.new("nope", os.path.join(self.tmp, "x"))
        self.assertIn("recital-dvd", cm.exception.hint)
        # (the preset itself is not changed by a project made from it)
        self.assertEqual(presets.project("recital-dvd")["disc"]["label"], "RECITAL")


class TestCli(Base):
    def test_list_and_new(self):
        code, r = run_cli("new", "--list-presets")
        self.assertEqual((code, [x["id"] for x in r["presets"]]), (0, IDS), r)
        b = os.path.join(self.tmp, "concert")
        code, r = run_cli("new", b, "--preset", "concert-hifi-bluray", "--label", "LIVE_2026")
        self.assertEqual((code, r["slots"]), (0, ["concert"]), r)
        data = read(os.path.join(b, PROJECT_FILENAME))
        self.assertEqual((data["disc"]["label"], data["disc"]["format"]), ("LIVE_2026", "bluray"))
        code, r = run_cli("new", b, "--preset", "home-movies")
        self.assertNotEqual(code, 0)
        code, r = run_cli("new", b, "--preset", "home-movies", "--force")
        self.assertEqual(code, 0, r)
        code, r = run_cli("new", os.path.join(self.tmp, "y"), "--preset", "nope")
        self.assertNotEqual(code, 0)
        self.assertIn("no preset 'nope'", json.dumps(r))
        # without a preset: an empty project, as the app's OK makes
        e = os.path.join(self.tmp, "empty")
        code, r = run_cli("new", e, "--standard", "PAL")
        self.assertEqual(code, 0, r)
        self.assertEqual(read(os.path.join(e, PROJECT_FILENAME)),
                         {"version": 1, "disc": {"label": "MY_DISC", "standard": "PAL",
                                                 "aspect": "16:9", "target": "DVD5"},
                          "titles": [], "menus": []})
        # the presets are not the person's templates: never listed, renamed or deleted there
        code, r = run_cli("template", "list")
        self.assertEqual((code, r["templates"]), (0, []), r)
        self.assertNotEqual(run_cli("template", "delete", "recital-dvd")[0], 0)


@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestEveryPresetBuilds(Base):
    def test_validate_and_build(self):
        clip = os.path.join(self.tmp, "clip.mp4")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y",
                        "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30",
                        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                        "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-shortest", clip], check=True)
        for pid in IDS:
            with self.subTest(pid):
                d = os.path.join(self.tmp, pid)
                code, r = run_cli("new", d, "--preset", pid)
                self.assertEqual(code, 0, r)
                code, r = run_cli("validate", d)
                self.assertNotEqual(code, 0)                  # the slots are empty
                shutil.copy(clip, os.path.join(d, "media", "clip.mp4"))
                path = os.path.join(d, PROJECT_FILENAME)
                data = read(path)
                for t in data["titles"]:
                    t["source"] = "media/clip.mp4"
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                code, r = run_cli("validate", d)
                self.assertEqual(code, 0, r)
                out = os.path.join(d, "out")
                code, r = run_cli("build", d, "-o", out, "--fast")
                self.assertEqual(code, 0, r)
                bd = data["disc"].get("format") == "bluray"
                if bd:
                    stream = os.path.join(out, "BDMV", "STREAM")
                    first = os.path.join(stream, sorted(os.listdir(stream))[0])
                else:
                    first = os.path.join(out, "VIDEO_TS", "VTS_01_1.VOB")
                self.assertTrue(os.path.isfile(first), first)
                if data["titles"][0]["audio"]["codec"] == "lpcm":
                    # the sound on the disc is LPCM
                    codecs = subprocess.run(
                        ["ffprobe", "-v", "error", "-select_streams", "a",
                         "-show_entries", "stream=codec_name,sample_rate", "-of", "csv=p=0",
                         first], capture_output=True, text=True).stdout.split()
                    self.assertIn("pcm_bluray,48000" if bd else "pcm_dvd,48000", codecs)


class TestServer(Base):
    def setUp(self):
        super().setUp()
        self.dir = os.path.join(self.tmp, "proj")
        os.makedirs(self.dir)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)

    def test_list_and_new(self):
        code, r = self.s.call("/api/project_templates")
        self.assertEqual(code, 200, r)
        self.assertEqual(r["templates"], [])                  # the person's own: none
        self.assertEqual([x["id"] for x in r["presets"]], IDS)
        self.assertEqual(r["presets"][2]["name"]["ja"], "コンサート・高音質（Blu-ray、LPCM 24 ビット 48 kHz）")
        code, r = self.s.call("/api/new", "POST", {"preset": "wedding-bluray", "label": "",
                                                   "standard": "PAL", "aspect": "16:9"})
        self.assertEqual(code, 200, r)
        disc = r["project"]["disc"]
        self.assertEqual((disc["label"], disc["standard"], disc["format"]),
                         ("WEDDING", "PAL", "bluray"))
        self.assertEqual([t["id"] for t in r["project"]["titles"]], ["ceremony", "reception"])
        self.assertIn("title 'ceremony' has no recording yet: add its video",
                      [i["message"] for i in r["check"]["issues"]])
        code, r = self.s.call("/api/new", "POST", {"preset": "nope", "force": True})
        self.assertNotEqual(code, 200)
        # never renamed or deleted as a template
        self.assertNotEqual(self.s.call("/api/delete_project_template", "POST",
                                        {"template": "wedding-bluray"})[0], 200)


class TestMcp(Base):
    def test_create_from_preset(self):
        from oncemore import mcp
        from .test_mcp import MODERN
        server = mcp.Server([self.tmp])

        def call(name, **args):
            r = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                               "params": {"name": name, "arguments": args, "_meta": MODERN}})
            return r["result"]
        r = call("project_templates")
        self.assertEqual([x["id"] for x in r["structuredContent"]["presets"]], IDS)
        d = os.path.join(self.tmp, "mcp")
        r = call("create_project", folder=d, preset="concert-hifi-dvd", label="LIVE")
        self.assertFalse(r.get("isError"), r)
        self.assertEqual(r["structuredContent"]["slots"], ["concert"])
        data = read(os.path.join(d, PROJECT_FILENAME))
        self.assertEqual((data["disc"]["label"], data["titles"][0]["audio"]["codec"]),
                         ("LIVE", "lpcm"))
        self.assertTrue(call("create_project", folder=os.path.join(self.tmp, "m2"),
                             preset="nope").get("isError"))


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestPresetsApp(Base):
    def test_new_project_dialog(self):
        from .test_gui import TestGuiBrowser
        for locale, group, name in (("en-US", "Built-in presets", "Home movies / slideshow (DVD)"),
                                    ("ja-JP", "組み込みのプリセット",
                                     "ホームビデオ・スライドショー（DVD）")):
            d = os.path.join(self.tmp, locale)
            os.makedirs(d)
            s = GuiServer(d)
            self.addCleanup(s.close)
            with sync_playwright() as p:
                browser = TestGuiBrowser.launch(self, p)
                page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(f"{s.base}/#token={s.app.token}")
                page.wait_for_selector("#np-tpl:not([hidden])")
                # the presets, in a group of their own, with their descriptions
                self.assertEqual(page.locator("#np-template optgroup").first.get_attribute("label"),
                                 group)
                self.assertEqual(page.locator("#np-template optgroup").count(), 1)
                page.select_option("#np-template", "preset:home-movies")
                self.assertEqual(page.locator("#np-template option:checked").inner_text(), name)
                want = presets.list_presets(locale[:2])[4]["description"]
                self.assertIn(want, page.inner_text("#np-tpl-desc"))
                page.fill("#np-label", "FAMILY_2026")
                page.select_option("#np-std", "PAL")
                page.click("#np-from-template")
                page.wait_for_selector(".nav-item[data-view=title][data-id=movies]")
                data = read(os.path.join(d, PROJECT_FILENAME))
                self.assertEqual((data["disc"]["label"], data["disc"]["standard"]),
                                 ("FAMILY_2026", "PAL"))
                self.assertEqual(data["titles"][0]["audio"]["loudness"], -23)
                self.assertEqual(errors, [])
                browser.close()


if __name__ == "__main__":
    unittest.main()
