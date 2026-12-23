"""Errors, check issues and API errors carry a stable code and its params
beside the English message, and the app says them in Japanese from those
(DECISIONS §189)."""

import json
import os
import re
import shutil
import tempfile
import time
import unittest
from unittest import mock

from oncemore import graph, menu, tools
from oncemore.errors import MissingToolsError, OncemoreError, ProjectError, coded, issue
from oncemore.project import build_project
from oncemore.scaffold import sample_project

from .helpers import ROOT, run_cli
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

APP_JS = os.path.join(ROOT, "oncemore", "gui", "static", "app.js")
# code="x" (a raise, an err() call, issue(), a server answer); and in
# graph.py, whose notes are dicts, "code": "x" ("code" keys elsewhere, as the
# names dialog's notes, are not errors and have strings of their own)
CODE = re.compile(r"""\bcode=["']([a-z][a-z0-9_]*)["']""")
NOTE_CODE = re.compile(r"""["']code["']\s*:\s*["']([a-z][a-z0-9_]*)["']""")


def package_codes():
    found = {}
    for top, dirs, files in os.walk(os.path.join(ROOT, "oncemore")):
        dirs[:] = [d for d in dirs if d not in ("_vendor", "__pycache__")]
        for name in files:
            if name.endswith(".py"):
                path = os.path.join(top, name)
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                    for c in CODE.findall(text) + (NOTE_CODE.findall(text)
                                                   if name == "graph.py" else []):
                        found.setdefault(c, os.path.relpath(path, ROOT))
    return found


def i18n_blocks():
    with open(APP_JS, encoding="utf-8") as f:
        js = f.read()
    start = js.index("const I18N = {")
    body = js[start:js.index("\n};", start)]
    return body.split("\n  ja: {")


def write_project(directory, data):
    with open(os.path.join(directory, "project.oncemore.json"), "w", encoding="utf-8") as f:
        json.dump(data, f)


def missing_media_project(directory):
    """The sample project (its media made), with the first title's video gone."""
    s = GuiServer(directory)
    try:
        s.call("/api/new", "POST", {"sample": True})
    finally:
        s.close()
    with open(os.path.join(directory, "project.oncemore.json"), encoding="utf-8") as f:
        data = json.load(f)
    data["titles"][0]["source"] = "media/gone.mp4"
    write_project(directory, data)
    return data


class TestCodesHaveStrings(unittest.TestCase):
    def test_every_code_has_english_and_japanese(self):
        codes = package_codes()
        self.assertGreaterEqual(len(codes), 40, sorted(codes))
        en, ja = i18n_blocks()
        for code, where in sorted(codes.items()):
            for lang, block in (("en", en), ("ja", ja)):
                self.assertRegex(block, rf"[{{,\s]err_{code}:\s*\"", f"{code} ({where}): no {lang}")

    def test_scan_finds_the_forms_used(self):
        self.assertEqual(CODE.findall('raise X("m", code="no_menu")  {"code": "x"}'), ["no_menu"])
        self.assertEqual(NOTE_CODE.findall('{"code": "nav_stops_after"}'), ["nav_stops_after"])
        self.assertIn("nav_stops_after", package_codes())


class TestCodesCarried(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-codes-"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def issues(self, data, check_files=False):
        with self.assertRaises(ProjectError) as cm:
            build_project(data, os.path.join(self.dir, "p.json"), check_files=check_files)
        return cm.exception

    def test_helpers(self):
        self.assertEqual(issue("a", "m"), {"path": "a", "message": "m"})
        self.assertEqual(issue("a", "m", "no_menu", id="x"),
                         {"path": "a", "message": "m", "code": "no_menu", "params": {"id": "x"}})
        self.assertEqual(coded(OncemoreError("m")), {})
        self.assertEqual(coded(OncemoreError("m", code="busy")), {"code": "busy", "params": {}})

    def test_missing_media_and_links(self):
        data = sample_project()
        data["titles"][0]["source"] = "media/gone.mp4"
        data["menus"][0]["buttons"][0]["action"] = "menu:nowhere"
        e = self.issues(data, check_files=True)
        self.assertEqual(e.code, "project_invalid")
        by_path = {i["path"]: i for i in e.issues}
        gone = by_path["titles[0].source"]
        # the English message is as it was; the code and params beside it
        self.assertEqual(gone["message"], "file not found: media/gone.mp4")
        self.assertEqual((gone["code"], gone["params"]), ("file_not_found", {"file": "media/gone.mp4"}))
        link = by_path["menus[0].buttons[0].action"]
        self.assertEqual((link["code"], link["params"]), ("no_menu", {"id": "nowhere"}))

    def test_empty_slot_and_schema(self):
        data = sample_project()
        del data["titles"][1]["source"]
        e = self.issues(data, check_files=True)
        slot = [i for i in e.issues if i["path"] == "titles[1].source"][0]
        self.assertEqual((slot["code"], slot["params"]), ("no_recording", {"title": "t2"}))
        data = sample_project()
        data["disc"]["standard"] = "SECAM"
        e = self.issues(data)
        self.assertEqual(e.code, "schema_invalid")
        self.assertTrue(e.issues[0]["message"].startswith("must be one of"))

    def test_navigation_notes(self):
        data = sample_project()
        data["titles"].append({"id": "t3", "source": data["titles"][0]["source"]})
        data["menus"][0]["buttons"][0]["action"] = "title:t1"      # no play all
        p = build_project(data, os.path.join(self.dir, "p.json"), check_files=False)
        notes = [n for n in graph.check(p, codes=True) if n["path"] == "title:t3"]
        self.assertEqual(notes[0]["code"], "nav_title_unreached")
        self.assertEqual(notes[0]["params"], {"title": "t3"})
        # the command line's notes stay as they were
        self.assertNotIn("code", [n for n in graph.check(p) if n["path"] == "title:t3"][0])

    def test_fonts_and_tools(self):
        with self.assertRaises(OncemoreError) as cm:
            menu.find_font(os.path.join(self.dir, "none.ttf"), "x")
        self.assertEqual((cm.exception.code, cm.exception.params), ("font_not_found", {"font": "none.ttf"}))
        with mock.patch.object(tools, "find", return_value=None), \
                self.assertRaises(MissingToolsError) as cm:
            tools.require(["ffmpeg"])
        self.assertEqual(cm.exception.code, "tools_missing")
        self.assertEqual(cm.exception.params["tools"], "ffmpeg")
        self.assertTrue(cm.exception.message.startswith("Missing external tools: ffmpeg not found"))

    def test_cli_output_unchanged(self):
        data = sample_project()
        data["titles"][0]["source"] = "media/gone.mp4"
        write_project(self.dir, data)
        rc, out, err = run_cli("validate", self.dir)
        self.assertEqual(rc, 2, err)
        self.assertIn("\n  - titles[0].source: file not found: media/gone.mp4\n", err)
        self.assertNotIn("file_not_found", err + out)


class TestServerCodes(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-codes-srv-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.data = missing_media_project(self.dir)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)

    def test_check_result(self):
        r = self.s.app.check(self.data)
        gone = [i for i in r["issues"] if i["path"] == "titles[0].source"][0]
        self.assertEqual(gone["code"], "file_not_found")

    def test_api_errors(self):
        code, r = self.s.call("/api/new", "POST", {})
        self.assertEqual((code, r["code"]), (422, "project_exists"), r)
        code, r = self.s.call("/api/switch", "POST", {"path": os.path.join(self.dir, "nope")})
        self.assertEqual((code, r["code"]), (404, "not_found"), r)
        self.assertTrue(r["error"].startswith("not found: "))
        code, r = self.s.call("/api/build", "POST", {"kind": "cd"})
        self.assertEqual((code, r["code"], r["params"]), (400, "bad_request",
                                                         {"detail": "kind must be iso, folder or disc"}))
        self.assertEqual(r["error"], "bad request: kind must be iso, folder or disc")

    def test_build_error_event(self):
        code, r = self.s.call("/api/build", "POST", {"kind": "folder"})
        self.assertEqual(code, 200, r)
        for _ in range(200):
            _, j = self.s.call(f"/api/jobs/{r['job']}")
            if j["done"]:
                break
            time.sleep(0.05)
        err = [e for e in j["events"] if e["event"] == "error"][0]
        self.assertEqual(err["code"], "project_invalid")
        self.assertIn("file_not_found", [i.get("code") for i in err["issues"]])


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestJapaneseErrors(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-codes-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        missing_media_project(self.dir)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)

    def open(self, p, locale):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.locator("#st-issues").wait_for(timeout=120000)
        return browser, page, errors

    def test_check_and_build_in_japanese(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, "ja-JP")
            page.click("#st-issues")
            text = page.inner_text("#modal-body")
            self.assertIn("ファイルが見つかりません（media/gone.mp4）。", text)
            self.assertIn("タイトル「Sample Title A」の映像", text)
            self.assertNotIn("file not found", text)
            self.assertEqual(page.get_attribute("#modal-body .path", "title"), "titles[0].source")
            page.keyboard.press("Escape")
            page.click("[data-lt=build]")
            page.click("#start")
            # (it does not begin what cannot be finished, and says why: §514)
            page.wait_for_function("() => document.body.innerText.includes('このままではビルドできません')", timeout=120000)
            text = page.inner_text("body")
            self.assertIn("ファイルが見つかりません（media/gone.mp4）。", text)
            self.assertNotIn("invalid project", text)
            # the shapes of the schema's messages, an API error and a path of a button
            said = page.evaluate("""() => [
                errText({path: "disc.standard", message: "must be one of 'NTSC', 'PAL'"}),
                errText({message: "expected integer, got string"}),
                errText({message: "missing required property 'id'"}),
                errText(Object.assign(new Error("bad request: x"), {data: {error: "bad request: x", code: "bad_request", params: {detail: "x"}}})),
                errText({message: "something new"}),
                pathText("menus[0].buttons[1].action"),
                pathText("title:t2")]""")
            self.assertEqual(said, ["'NTSC', 'PAL' のどれかにしてください。", "整数にしてください（今は文字です）。",
                                    "「id」がありません。", "要求の内容が正しくありません（x）。",
                                    "something new", "メニュー「main」のボタン「CHAPTERS」のリンク先",
                                    "タイトル「Sample Title B」"])
            self.assertEqual(errors, [])
            browser.close()

    def test_english_unchanged(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, "en-US")
            page.click("#st-issues")
            text = page.inner_text("#modal-body")
            # (the place by its name, as in Japanese; the path itself stays in the tooltip; §514)
            self.assertIn('Title "Sample Title A" › video', text)
            self.assertEqual(page.get_attribute("#modal-body .path", "title"), "titles[0].source")
            self.assertIn("file not found: media/gone.mp4", text)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
