"""Making the disc, as people tried it by hand (DECISIONS §514): what is chosen
is what is burned, a burn's words reach the person, and what a build or a check
found leads to its place, in the page's language and by the names shown."""
import ast
import base64
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

from oncemore import author, encode, project, subtitles
from oncemore._vendor.dvdcc import captions
from tests import test_gui, test_said_in_japanese_476 as said_476, test_seen_469
from tests.helpers import small_image
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


class Page(unittest.TestCase):
    """A project of its own for each class, and its page."""
    LANG = "ja-JP"
    SIZE = (1400, 900)

    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.mkdtemp(prefix="oncemore-514-")
        cls.addClassCleanup(shutil.rmtree, cls.top, ignore_errors=True)
        cls.dir = os.path.join(cls.top, "Recital")
        os.makedirs(cls.dir)
        cls.make(cls.dir)
        cls.server = test_gui.GuiServer(cls.dir)
        cls.addClassCleanup(cls.server.close)

    make = staticmethod(test_seen_469.make_project)

    def page(self, p, lang=None):
        browser = test_gui.TestGuiBrowser.launch(None, p)
        page = browser.new_page(viewport=dict(zip(("width", "height"), self.SIZE)), locale=lang or self.LANG)
        self.errors, self.said = [], []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("dialog", lambda d: (self.said.append(d.message), d.accept()))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(page, "S.project?.titles?.length && document.querySelector('#sidebar .nav-item')")
        return page


def drop(page, selector, path):
    """A file dropped from the Finder: the page gets its name and what is in it."""
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode()
    page.evaluate("""([sel, name, b]) => {
      const d = new DataTransfer(), s = atob(b);
      d.items.add(new File([Uint8Array.from(s, (c) => c.charCodeAt(0))], name));
      for (const e of ["dragenter", "dragover", "drop"]) document.querySelector(sel).dispatchEvent(new DragEvent(e, { bubbles: true, cancelable: true, dataTransfer: d }));
    }""", [selector, os.path.basename(path), data])


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestChosenImage(Page):
    """The image burned is the one shown as chosen, and no other."""
    OFF = "document.querySelector('#fb-ok').disabled"
    SAYS = "document.querySelector('#fb-err').textContent"
    CHOSEN = "[...document.querySelectorAll('#fb-list [aria-selected=true]')].map((e) => e.dataset.iso || e.dataset.file).join()"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.out, cls.other = os.path.join(cls.dir, "output"), os.path.join(cls.top, "elsewhere")
        for path, n in ((cls.out + "/one.iso", 5000), (cls.out + "/two.iso", 7000), (cls.other + "/keep.iso", 9000),
                        (cls.other + "/photo.jpg", 100), (cls.other + "/letter.doc", 100)):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(b"x" * n)

    def go(self, page, path):
        page.fill("#fb-path", path)
        page.keyboard.press("Tab")

    def test_nothing_is_chosen_once_another_folder_is_asked_for(self):
        with sync_playwright() as p:
            page = self.page(p)
            for command, one, folder in (("burn_image", "[data-iso='one.iso']", self.out), ("link_files", "[data-file='photo.jpg']", self.other)):
                with self.subTest(command):
                    page.evaluate(f"void runCommand('{command}')")
                    page.locator("#fb-list button").first.wait_for()
                    self.go(page, folder)
                    page.locator("#fb-list " + one).wait_for()
                    # a folder that is not there
                    page.click("#fb-list " + one)
                    until(page, "!" + self.OFF)
                    self.go(page, "/nowhere/x")
                    until(page, self.SAYS)
                    self.assertEqual(page.evaluate(f"[{self.OFF}, {self.CHOSEN}]"), [True, ""])
                    # and the folder above, which is
                    page.click("#fb-list " + one)
                    until(page, "!" + self.OFF)
                    self.assertEqual(page.evaluate(self.SAYS), "")       # (the old refusal is gone)
                    page.click("#fb-up")
                    page.locator("#fb-list " + one).wait_for(state="detached")
                    self.assertTrue(page.evaluate(self.OFF))
                    page.evaluate("closeModal()")
            # a disc's titles: the same
            page.evaluate("""() => { const real = api; window.api = (u, o) => /^\\/api\\/(disc|reopen)_titles/.test(u) && !u.includes('nowhere')
              ? Promise.resolve({ path: 'x', label: 'X', kind: 'dvd', notes: [], titles: [{ number: 1, duration: 5, chapters: [], audio: [], subtitles: [], video: {}, why: [], tick: true, as_is: true }] }) : real(u, o); }""")
            page.evaluate("void runCommand('import_disc')")
            if page.evaluate("is2()"):             # (2.0's list shows the images, and one is chosen there; §497)
                self.go(page, self.other)
                page.click("#fb-list [data-iso='keep.iso']")
            until(page, "document.querySelector('#fb-ok') && !" + self.OFF)
            self.go(page, "/nowhere/x")
            until(page, self.SAYS)
            self.assertTrue(page.evaluate(self.OFF))
            self.assertEqual(self.errors, [])

    def test_the_answer_to_the_image_chosen_last_counts(self):
        with sync_playwright() as p:
            page = self.page(p)
            page.evaluate("void runCommand('burn_image')")
            page.locator("#fb-list [data-iso='two.iso']").wait_for()
            held = []
            page.route("**/api/disc_image?*", lambda route: held.append(route))
            page.click("#fb-list [data-iso='one.iso']")
            page.click("#fb-list [data-iso='two.iso']")
            while len(held) < 2:
                page.wait_for_timeout(50)
            held[1].continue_()
            until(page, "!" + self.OFF)
            with page.expect_response("**/api/disc_image?*"):
                held[0].continue_()
            page.unroute("**/api/disc_image?*")
            page.click("#fb-ok")
            page.locator("#bi-path").wait_for()
            self.assertEqual((os.path.basename(page.inner_text("#bi-path")), self.errors), ("two.iso", []))

    def test_a_file_typed_or_dropped(self):
        with sync_playwright() as p:
            page = self.page(p)
            page.evaluate("void runCommand('burn_image')")
            page.locator("#fb-list [data-iso='one.iso']").wait_for()
            # typed, and no image: what it is, not that it is not there
            self.go(page, self.other + "/photo.jpg")
            until(page, self.SAYS)
            self.assertIn("「photo.jpg」はディスクイメージではありません", page.evaluate(self.SAYS))
            page.click("#fb-list [data-iso='keep.iso']")
            until(page, "!" + self.OFF)
            self.assertEqual(page.evaluate(self.SAYS), "")
            # dropped on the dialog: chosen when its folder is shown
            drop(page, "#modal", self.out + "/one.iso")
            until(page, self.SAYS)
            self.assertEqual(page.evaluate(f"[{self.OFF}, {self.CHOSEN}]"), [True, ""])
            self.go(page, self.out)
            until(page, f"!{self.OFF} && {self.CHOSEN} === 'one.iso' && !{self.SAYS}")
            page.evaluate("closeModal()")
            # dropped on the window: no file of the project, so what it is for is asked
            sent = []
            page.on("request", lambda r: sent.append(r.url) if "/api/upload" in r.url else None)
            drop(page, "body", self.out + "/two.iso")
            page.click("#di-burn")
            until(page, f"document.querySelector('#bi-info') && !{self.OFF} && {self.CHOSEN} === 'two.iso'")
            drop(page, "body", self.other + "/keep.iso")
            until(page, self.SAYS)
            page.evaluate("closeModal()")
            drop(page, "body", self.other + "/keep.iso")
            page.click("#di-import")
            page.locator("#dk-titles").wait_for()
            self.assertEqual((sent, self.said, self.errors), ([], [], []))
            # a recording's own path typed where one is linked
            page.evaluate("void runCommand('link_files')")
            page.locator("#fb-list button").first.wait_for()
            self.go(page, self.other + "/letter.doc")
            until(page, self.SAYS)
            self.assertIn("「letter.doc」", page.evaluate(self.SAYS))
            self.go(page, self.other + "/photo.jpg")
            until(page, f"!{self.OFF} && {self.CHOSEN} === 'photo.jpg'")

    def test_the_folder_of_a_file(self):
        """/api/dirs with a file's own path."""
        code, r = self.server.call("/api/dirs?files=iso&path=" + self.other + "/photo.jpg")
        self.assertEqual((code, os.path.basename(r["path"]), r["named"], [f["name"] for f in r["files"]]), (200, "elsewhere", "photo.jpg", ["keep.iso"]))
        self.assertNotIn("named", self.server.call("/api/dirs?path=" + self.other)[1])
        self.assertEqual(self.server.call("/api/dirs?path=" + self.other + "/none.jpg")[0], 404)


WRITER = r"""#!/bin/sh
# growisofs in the tests: it writes nothing, and says what the file `mode` beside it asks for, where the real one
# says it (its errors on stderr)
here=$(dirname "$0"); mode=$(cat "$here/mode"); echo "$@" >> "$here/calls"
[ "$mode" = second ] && { [ "$(grep -c . "$here/calls")" -eq 2 ] && mode=used || mode=well; }
case "$mode" in
  used) echo ':-( /dev/sr0: media is not blank' >&2; exit 1;;
  unknown) echo ':-( /dev/sr0: media is not recognized as recordable DVD: 10' >&2; exit 1;;
  busy) echo ':-( unable to open64("/dev/sr0"): Device or resource busy' >&2; exit 1;;
  small) echo ':-( /dev/sr0: 2295104 blocks are free, 4000000 to be written!' >&2; exit 1;;
  scratched) echo ':-[ WRITE@LBA=2e0h failed with SK=3h/ASC=0Ch/ACQ=00h]: Input/output error' >&2; exit 5;;
esac
for i in 2 5 9; do echo "  ${i}0000000/100000000 (${i}0.0%) @4.0x, remaining 0:05"; sleep 0.2; done
[ "$mode" = slow ] && while [ "$(cat "$here/mode")" = slow ]; do sleep 0.1; done
[ "$(cat "$here/mode")" = scratched ] && { echo ':-[ WRITE@LBA=2e0h failed with SK=3h/ASC=0Ch/ACQ=00h]: Input/output error' >&2; exit 5; }
exit 0
"""


@unittest.skipIf(sys.platform == "darwin", "a Mac burns with its own program")
@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestBurn(Page):
    """What the disc writer says reaches the person (a writer that says it on stderr, as growisofs does)."""

    @classmethod
    def setUpClass(cls):
        cls.tool = tempfile.mkdtemp(prefix="oncemore-514-writer-")
        cls.addClassCleanup(shutil.rmtree, cls.tool, ignore_errors=True)
        exe = os.path.join(cls.tool, "growisofs")
        with open(exe, "w", encoding="utf-8") as f:
            f.write(WRITER)
        os.chmod(exe, 0o755)
        env = unittest.mock.patch.dict(os.environ, {"PATH": cls.tool + os.pathsep + os.environ["PATH"]})
        env.start()
        cls.addClassCleanup(env.stop)
        cls.writes("well")
        super().setUpClass()
        cls.iso = os.path.join(cls.dir, "output", "one.iso")
        os.makedirs(os.path.dirname(cls.iso))
        small_image(cls.iso)               # (a burn takes no file that is not one; §517)

    @classmethod
    def writes(cls, mode):
        with open(os.path.join(cls.tool, "mode"), "w", encoding="utf-8") as f:
            f.write(mode)
        open(os.path.join(cls.tool, "calls"), "w", encoding="utf-8").close()

    def calls(self):
        with open(os.path.join(self.tool, "calls"), encoding="utf-8") as f:
            return f.read().splitlines()

    def page(self, p, lang=None):
        page = super().page(p, lang)
        page.evaluate("is2() && store.set('try_disc', false)")       # (the image here is none that could be tried; §496)
        return page

    def box(self, page):
        page.evaluate("closeModal()")
        page.evaluate("(path) => { S.recorder = '/dev/sr0'; burnImageRun({ path, kind: 'dvd', bytes: 5000 }); }", self.iso)
        page.locator("#bi-go").wait_for()

    def test_why_it_failed_is_said(self):
        want = {"used": "空のディスクが入っていないか", "unknown": "空のディスクが入っていないか", "busy": "ドライブが使用中です",
                "small": "このディスクに入りきりません", "scratched": "速度を落として試してください"}
        with sync_playwright() as p:
            page = self.page(p)
            for mode, says in want.items():
                with self.subTest(mode):
                    self.writes(mode)
                    self.box(page)
                    page.click("#bi-go")
                    until(page, "document.querySelector('#bi-error')")
                    told = page.inner_text("#bi-error")
                    self.assertIn(says, told)
                    self.assertIn(":-", told)                       # (the writer's own words, for who asks for help)
                    self.assertNotIn("burn.log", told)              # (this writer's log has another name, on the line below)
                    self.assertIn("burn-dev_sr0.log", told)
            self.assertEqual(self.errors, [])

    def test_the_next_copy_waits_for_a_blank_disc(self):
        with sync_playwright() as p:
            page = self.page(p)
            self.writes("second")                  # (the disc just written is still in the drive the first time it looks)
            self.box(page)
            page.check("#bi-auto")
            page.fill("#bi-copies", "2")
            page.keyboard.press("Tab")
            page.click("#bi-go")
            until(page, "document.querySelector('.bi-lane-state')?.innerText.includes('空のディスクを待っています')")
            until(page, "document.querySelector('.bi-lane-state')?.innerText.includes('2 枚書き込みました')")
            self.assertEqual((len(self.calls()), self.errors), (3, []))


    def test_a_burn_goes_on_behind_its_closed_dialog(self):
        sign = "document.querySelector('#st-burn')?.innerText"
        with sync_playwright() as p:
            page = self.page(p)
            self.writes("slow")
            self.box(page)
            self.assertIsNone(page.evaluate(sign + " ?? null"))
            page.click("#bi-go")
            until(page, "document.querySelector('.bi-lane-state')?.innerText.includes('%')")
            page.keyboard.press("Escape")
            until(page, f"/^ディスクに書き込み中 \\d+% · /.test({sign})")
            # another dialog stays the one that is open
            page.evaluate("void runCommand('preferences')")
            at = page.evaluate("S.burnImage.lanes[0].job.elapsed")
            until(page, f"S.burnImage.lanes[0].job.elapsed > {at + 1}")
            self.assertEqual(page.inner_text("#modal-body h2"), "環境設定")
            page.keyboard.press("Escape")
            # Build cannot start now: it says so, and shows what runs
            page.click("[data-lt=build]")
            page.click("#start")
            until(page, "document.querySelector('#modal-body .bi-lane-state')?.offsetParent")
            self.assertEqual(self.said, ["ディスクへの書き込みが動いています。"])
            page.keyboard.press("Escape")
            # its end is told until it has been looked at
            self.writes("well")
            until(page, sign + " === '✓ ディスクに書き込みました'")
            page.click("#st-burn")
            self.assertIn("1 枚書き込みました", page.inner_text("#bi-state"))
            page.keyboard.press("Escape")
            self.assertIsNone(page.evaluate(sign + " ?? null"))
            # (it fails once its dialog is closed: before that, the dialog tells its end)
            self.writes("slow")
            self.box(page)
            page.click("#bi-go")
            until(page, "document.querySelector('.bi-lane-state')?.innerText.includes('%')")
            page.keyboard.press("Escape")
            until(page, f"/^ディスクに書き込み中/.test({sign})")
            self.writes("scratched")
            until(page, sign + " === '✕ 書き込みに失敗しました'")
            page.click("#st-burn")
            self.assertIn("速度を落として試してください", page.inner_text("#bi-error"))
            self.assertEqual(self.errors, [])

    def test_the_image_of_a_build_written_after_all(self):
        with sync_playwright() as p:
            page = self.page(p)
            page.click("[data-lt=build]")
            page.evaluate("""(image) => { S.recorder = '/dev/sr0'; S.job = { id: 'x', done: true, ok: false };
                S.jobEvents = [{ event: 'step', step: 'burn', message: 'Burning' }, { event: 'error', code: 'burn_failed', message: 'burning the disc failed', image }]; renderSidebar(); }""", self.iso)
            self.assertIn("書き込みに失敗しました", page.inner_text("#build-job"))
            for mode, end, says in (("scratched", "#bi-error", "書き込みに失敗しました"), ("well", "#bi-state", "✓ ディスクに書き込みました")):
                with self.subTest(mode):
                    self.writes(mode)
                    page.click("#burn-again")
                    page.click("#bi-go")
                    until(page, f"document.querySelector('{end}') && !burnRunning()")
                    page.keyboard.press("Escape")
                    self.assertIn(says, page.inner_text("#build-job"))
            self.assertEqual(page.locator("#build-job .result-err, #build-job .step-failed").count(), 0)
            self.assertIn("one.iso", page.inner_text("#build-job .result-ok"))
            self.assertEqual(self.errors, [])


def not_writable():
    """A folder that may not be written here though its mode lets its owner: the system's, and for root a disk that only reads."""
    if os.geteuid():
        return "/usr"
    with open("/proc/mounts", encoding="utf-8") as f:
        mounts = [line.split() for line in f]
    return next((m[1] for m in mounts if "ro" in m[3].split(",") and os.path.isdir(m[1])), None)


def refusals():
    """({what a project is refused with, and no code says: where}, [(where, expression) of the ones that pass on what another
    said])."""
    out, passed = {}, []
    for path in sorted(glob.glob(os.path.join(said_476.ENGINE, "*.py"))):
        base = os.path.basename(path)
        if base in said_476.NOT_THE_PAGE | {"batch.py", "request.py", "errors.py"}:       # (the command line's; `issue` itself)
            continue
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for _, own in said_476.functions(tree):
            named = said_476.names(own)
            for n in own:
                if isinstance(n, ast.Dict):
                    d = {k.value: v for k, v in zip(n.keys, n.values) if isinstance(k, ast.Constant)}
                    if not {"path", "message"} <= set(d) or "code" in d:
                        continue
                    text = d["message"]
                elif isinstance(n, ast.Call) and ast.unparse(n.func) in ("self.err", "err", "issue") and len(n.args) == 2 \
                        and not any(k.arg == "code" for k in n.keywords):
                    text = n.args[1]
                else:
                    continue
                found = said_476.variants(text, named)
                if found:
                    out.update((t, f"{base}:{n.lineno}") for t in found)
                else:
                    passed.append((f"{base}:{n.lineno}", ast.unparse(text)))
    return {t: at for t, at in out.items() if not MIXED.search(t)}, passed


# (`name` is a sound's in one part of build.inspect and a moment's in another: no text has both)
MIXED = re.compile(r"^(DTS|AC-3) 7s must|(the|48 kHz) (the fade-in ending at|loop point) (source|can)")


def raised(module, *functions, before=""):
    """What those functions of a module refuse."""
    return {before + t: f"{module.__name__}.{f}" for f in functions for n in said_476.body_of(module, f)
            if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) for t in said_476.variants(n.exc.args[0]) or []}


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestSaid(Page):
    """What a check and a build find is said in the page's language, by the names the person gave, and leads to its place."""
    maxDiff = None

    @staticmethod
    def make(folder):
        test_seen_469.make_project(folder)
        path = os.path.join(folder, "project.oncemore.json")
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        d["titles"][0]["angles"] = ["media/two.mp4"]
        d["titles"].append({"id": "t4", "name": "Quiz", "source": "media/two.mp4", "in": 1, "out": 9, "end_action": "menu:main",
                            "buttons": [{"id": "a", "x": 100, "y": 300, "width": 80, "height": 40, "start": 2, "end": 6, "action": "title:t2"}]})
        d["menus"][0]["buttons"] += [{"id": "q", "label": "QUIZ", "x": 420, "y": 360, "action": "title:t4"},
                                     {"id": "m", "label": "MORE", "x": 120, "y": 410, "action": "menu:second"}]
        d["menus"].append({"id": "second", "pages": 2, "texts": [{"text": "First page", "x": 200, "y": 60, "page": 1},
                                                                 {"text": "At the edge", "x": 4, "y": 60, "page": 2}],
                           "buttons": [{"id": "back", "label": "BACK", "x": 120, "y": 300, "action": "menu:main"},
                                       {"id": "p", "label": "NEXT", "x": 300, "y": 300, "page": 1, "action": "page:2"},
                                       {"id": "z", "label": "LOW DOWN", "x": 300, "y": 446, "page": 2, "action": "title:t2"}]})
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f)

    def setUp(self):                          # (each test has the project as it was made)
        path = os.path.join(self.dir, "project.oncemore.json")
        if not hasattr(type(self), "made"):
            with open(path, encoding="utf-8") as f:
                type(self).made = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.made)

    def check(self, page):
        """プロジェクトをチェック… until it has answered."""
        page.evaluate("closeModal(); void runCheck()")
        done = "!document.querySelector('#modal').hidden && !document.querySelector('#check-cancel')"
        until(page, done)
        # A slideshow estimate precedes the full check on the Rust engine.
        if page.locator("#check-full").count():
            self.assertIn("概算", page.inner_text("#modal-body"))
            self.assertNotIn("ビルドできます", page.inner_text("#modal-body"))
            page.click("#check-full")
            until(page, done + " && !document.querySelector('#check-full')")
        return page.inner_text("#modal-body")

    def test_every_refusal_is_in_the_page_s_language(self):
        said, passed = refusals()
        self.assertGreater(len(said), 90)
        self.assertEqual({x for _, x in passed} - {"m", "str(e)", "e.message"}, set())     # (m: the schema's, whose shapes are test_error_codes')
        # what they pass on, and the reasons that are a sentence of their own
        for t in [t for t in said if t.endswith("as it is: 7")]:
            said.update({t[:-1] + why: said[t] for why in said_476.given(said_476.body_of(encode, "dvd_compliance"), "encode.py", {})})
            del said[t]
        said.update(raised(project, "parse_time", "parse_bitrate", "chapter_grid"), **raised(author, "script_registers"),
                    **raised(subtitles, "timecode_seconds"),
                    **raised(subtitles, "parse_srt", "parse_vtt", "parse_ass", "parse_text_script", "parse_fab_script", before="/media/7.srt: "),
                    **raised(captions, "parse_scc", before="/media/7.scc: "), **{"/media/7.srt: cannot decode subtitle file": "subtitles.load_subtitles"})
        said["a slideshow advanced by hand has no music or voice"] = "build.rs, title_sound"          # (2.0's alone: §491)
        said["menu 'main': the font family 'Name' has no bold italic face"] = "menu.rs, face_of"        # (§576)
        for own in ("text_frame", "text"):                     # (the engine's alone: §577)
            said[f'"{own}" is for text buttons; an image button has "frame", "shape" or "drawn"'] = "build.rs, inspect"
        with sync_playwright() as p:
            page = self.page(p)
            ask = "(l) => l.map((x) => errText({ path: 'titles[0].source', message: x }))"
            shown = page.evaluate(ask, list(said))
            self.assertEqual([f"{at}: {t} -> {ja}" for (t, at), ja in zip(said.items(), shown)
                              if not re.search("[ぁ-んァ-ヶ一-龠]", ja) or said_476.ENGLISH.search(ja)], [])
            self.assertEqual(page.evaluate("""(l) => [...SAID_PROBLEM.map(([re]) => [re, l]), ...SAID_COPY_DVD.map(([re]) => [re, l.map((x) => x.replace(/^.*as it is: /, ""))])]
                .filter(([re, l]) => !l.some((x) => re.test(x))).map(([re]) => String(re))""", list(said)), [])
            # in English its own words, but for a setting the project file names
            shown = self.page(p, "en-US").evaluate(ask, list(said))
            self.assertEqual([x for x in shown if re.search(r"transcode|audio\.\w|[a-z]_[a-z]|:\.\.\.|<title>", x)], [])

    def test_a_check_leads_to_what_it_found(self):
        gone, other = os.path.join(self.dir, "media", "two.mp4"), os.path.join(self.dir, "other.mp4")
        with sync_playwright() as p:
            page = self.page(p)
            told = self.check(page)
            self.assertIn("ビルドできます", told)
            # its warnings: by the words on a button, a page of a menu by its number
            for says in ("メニュー「second 2/2」：ボタン「LOW DOWN」がセーフエリアの外に", "メニュー「second 2/2」：1 番目のテキスト「At the edge」が"):
                self.assertIn(says, told)
            for way in ("#modal-body", "#st-warnings"):
                if way == "#st-warnings":                    # (the status bar's own list of them)
                    page.evaluate("closeModal()")
                    page.click(way)
                    self.assertIn("ボタン「LOW DOWN」がセーフエリアの外に", page.inner_text("#modal-body"))
                for words, element, at in (("LOW DOWN", {"kind": "button", "i": 2}, "span"), ("At the edge", {"kind": "text", "i": 1}, "button")):
                    with self.subTest(way, words=words):
                        page.evaluate("S.pages = {}; S.element = null")
                        page.locator("#modal-body .issues li", has_text=words).locator(at).click()
                        self.assertEqual(page.evaluate("[document.querySelector('#modal').hidden, S.sel, curPage(curMenu()), S.element]"),
                                         [True, {"view": "menu", "id": "second"}, 2, element])
                    page.evaluate("document.querySelector('#modal').hidden = false")
            # a file gone since: each place by its name, in the check, in the status bar and after a build
            os.rename(gone, other)
            try:
                told = self.check(page)
                for place in ("タイトル「Concert」のアングル 2\n", "タイトル「Joined」のクリップ 2 の映像\n", "タイトル「Quiz」の映像\n"):
                    self.assertIn(place, told)
                page.keyboard.press("Escape")
                self.assertIn("問題 3 件", page.inner_text("#statusbar"))
                page.click("#st-issues")
                self.assertIn("タイトル「Quiz」の映像", page.inner_text("#modal-body"))
            finally:
                os.rename(other, gone)
            self.check(page)
            page.keyboard.press("Escape")
            self.assertIn("問題なし", page.inner_text("#statusbar"))
            self.assertEqual(self.errors, [])

    def test_a_file_that_cannot_be_read(self):
        """A recording whose copy stopped, and a subtitle file that is none: each at its place, all at once."""
        cut, words = os.path.join(self.dir, "media", "途中まで.mp4"), os.path.join(self.dir, "media", "bad.srt")
        with open(os.path.join(self.dir, "media", "one.mp4"), "rb") as f:
            whole = f.read()
        with open(cut, "wb") as f:
            f.write(whole[:len(whole) // 3])                # (its index is at its end)
        with open(words, "w", encoding="utf-8") as f:
            f.write("1\n00:00:01,000 --> soon\nHello\n")
        reads = "途中まで.mp4 を読み取れません。コピーや録画が途中で止まったファイルかもしれません。"
        with sync_playwright() as p:
            page = self.page(p)
            page.evaluate("""commit((p) => { p.titles[0].subtitles[0].file = 'media/bad.srt'; p.titles[1].clips[1].source = p.titles[3].source = 'media/途中まで.mp4';
                p.menus[1].background_video = p.menus[0].buttons[0].transition = 'media/途中まで.mp4'; })""")
            until(page, "S.saveState === 'saved'")
            told = self.check(page)
            for place in ("タイトル「Joined」のクリップ 2 の映像", "タイトル「Quiz」の映像", "メニュー「main」のボタン「PLAY」の「リンクトランジション」", "メニュー「second」の背景の動画"):
                self.assertIn(place + "\n" + reads, told)
            self.assertIn("問題 4 件", told)
            self.assertIn("途中まで.mp4 を置き換え", told)                  # (another file in its place)
            page.locator("#modal-body .path", has_text="PLAY").click()
            self.assertEqual(page.evaluate("[S.sel, S.element]"), [{"view": "menu", "id": "main"}, {"kind": "button", "i": 0}])
            # a build says the same, without the program's own lines
            page.click("[data-lt=build]")
            page.click("#start")
            page.locator(".result-err").wait_for(timeout=600_000)
            told = page.inner_text(".result-err")
            self.assertIn("タイトル「Quiz」の映像 " + reads, told)
            for inside in ("moov", "Invalid data", "0x"):
                self.assertNotIn(inside, told)
            # (an MP4 that failed leaves nothing hidden behind)
            page.select_option("#bformat", "mp4")
            page.evaluate("S.job = null; S.jobEvents = []; renderSidebar()")
            page.click("#start")
            page.locator(".result-err").wait_for(timeout=600_000)
            self.assertIn("タイトル「Quiz」の映像 " + reads, page.inner_text(".result-err"))
            self.assertEqual([d for d, _, _ in os.walk(os.path.join(self.dir, "output")) if d.endswith(".work")], [])
            # the subtitles, once the recordings are there
            page.evaluate("""commit((p) => { p.titles[1].clips[1].source = p.titles[3].source = 'media/two.mp4';
                delete p.menus[1].background_video; delete p.menus[0].buttons[0].transition; })""")
            until(page, "S.saveState === 'saved'")
            told = self.check(page)
            self.assertIn("問題 1 件", told)
            self.assertRegex(told, "タイトル「Concert」の字幕トラック 1\n「bad.srt」")
            page.locator("#modal-body .path").click()
            self.assertEqual(page.evaluate("S.sel"), {"view": "title", "id": "t1"})
            self.assertEqual(self.errors, [])

    def test_a_picture_that_cannot_be_copied(self):
        with sync_playwright() as p:
            page = self.page(p)
            page.evaluate("commit((p) => { p.titles[1] = { id: 't2', name: 'Alone', source: 'media/one.mp4', end_action: 'menu:main', transcode: false }; })")
            until(page, "S.saveState === 'saved'")
            page.evaluate("select('title', 't2')")
            # (2.0 has a choice of three in place of the tick box, and says at once what is wrong for a DVD too; §502)
            new = page.evaluate("is2()")
            field, name = ("#ti-enc", "映像の入れ方") if new else ("#ti-copy", "再エンコードしない")
            page.locator(field).wait_for()
            on_dvd = "document.querySelector('#ti-enc-said')?.textContent.includes('MPEG-2 ではなく mpeg4')" if new else "!document.querySelector('#ti-copy-said')"
            until(page, on_dvd)
            told = self.check(page)
            self.assertIn("問題 1 件", told)                     # (its reasons are one problem)
            self.assertRegex(told, f"タイトル「Alone」の「{name}」\n.*映像が MPEG-2 ではなく mpeg4 です、.*" + ("「映像の入れ方」を「エンコードする」にすると" if new else "「再エンコードしない」を外すと"))
            page.keyboard.press("Escape")
            # the hint follows the format that Build makes, and so does what the status bar keeps
            page.click("[data-lt=build]")
            page.select_option("#bformat", "bluray")
            until(page, f"document.querySelector('{field}-said')?.textContent.includes('H.264 ではなく mpeg4')")
            # The DVD copy problem is gone. Quiz has its own DVD-only buttons.
            self.assertEqual(page.evaluate("S.faults.map(x => x.path)"), ["titles[3].buttons"])
            self.assertIn("映像上のボタン", page.evaluate("S.faults[0].message"))
            page.evaluate("window.quizButtons = P().titles[3].buttons; delete P().titles[3].buttons; renderStatus()")
            self.assertIn("問題なし", page.inner_text("#statusbar"))
            page.evaluate("P().titles[3].buttons = window.quizButtons; renderStatus()")
            page.select_option("#bformat", "dvd")
            until(page, on_dvd)
            self.assertIn("問題 1 件", page.inner_text("#statusbar"))
            # one that is not the title's to choose names the setting too
            page.evaluate("commit((p) => { p.titles[3].transcode = false; })")
            until(page, "S.saveState === 'saved'")
            self.assertIn(f"タイトル「Quiz」の「{name}」\n開始または終了を指定して切り出したタイトルには、「{'そのまま入れる' if new else name}」を設定できません。「すべて残す」で切り出しを解除してください。", self.check(page))
            self.assertEqual(self.errors, [])

    def test_what_fills_no_disc_is_not_measured_as_one(self):
        with sync_playwright() as p:
            page = self.page(p)
            page.evaluate("commit((p) => { p.menus[1].end_action = 'menu:main'; })")    # (said of a menu that never ends)
            until(page, "S.saveState === 'saved'")
            page.click("[data-lt=build]")
            for fmt, menus in (("mp4", False), ("web", True)):
                with self.subTest(fmt):
                    page.evaluate("closeModal()")
                    page.select_option("#bformat", fmt)
                    told = self.check(page)
                    self.assertIn("ビルドできます", told)
                    for disc in ("推定サイズ", "空き", "割合", "Mbit/s", "AC-3", "セーフエリア"):
                        self.assertNotIn(disc, told)
                    self.assertRegex(told, "Concert\\s+00:00:12\\s+2 チャプター")
                    self.assertEqual("メニュー「" in told, menus, told)
                    page.locator("#modal-body td span", has_text="Quiz").click()     # (a title in the list opens)
                    self.assertEqual(page.evaluate("S.sel"), {"view": "title", "id": "t4"})
                    page.click("[data-lt=build]")
            self.assertEqual(self.errors, [])

    def test_what_decides_comes_first(self):
        """Seven hours on one DVD: the picture will break into blocks, which is said before anything else, with the way out."""
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=navy:s=64x36:r=1", "-t", "12605", "-c:v", "mpeg4",
                        os.path.join(self.dir, "media", "long.mp4")], check=True)
        with sync_playwright() as p:
            page = self.page(p)
            page.evaluate("""commit((p) => { p.titles[1] = { id: 't2', name: 'Morning', source: 'media/long.mp4', chapters: ['0', '30:00', '1:00:00'] };
                p.titles[2] = { id: 't3', name: 'Evening', source: 'media/long.mp4' }; })""")
            until(page, "S.saveState === 'saved'")
            told = self.check(page)
            says = "Mbit/s しかなく、映像がブロック状に崩れて見えます"
            self.assertEqual(told.count(says), 1)
            self.assertLess(told.index(says), told.index("推定サイズ"), told)
            self.assertLess(told.index("2 枚のディスクに分ける"), told.index("推定サイズ"), told)
            self.assertLess(told.index("推定サイズ"), told.index("セーフエリア"), told)
            self.assertRegex(told, "Morning\\s+03:30:05\\s.*\\s3 チャプター · AC-3")
            page.click("#split-disc")
            page.locator("#split-go").wait_for()
            self.assertEqual(self.errors, [])


def steps():
    """[(step, text, where)]: what a build can say it is doing."""
    out = []
    for base in ("build.py", "web.py", "slideshow.py", "burn.py", "gui/server.py"):
        with open(os.path.join(said_476.ENGINE, base), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for _, own in said_476.functions(tree):
            named = said_476.names(own)
            for n in own:
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "step" and len(n.args) == 2:
                    out += [(n.args[0].value, x, f"{base}:{n.lineno}") for x in said_476.variants(n.args[1], named) or [""]]
    return out


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestQueue(TestSaid):
    """The build queue: what went wrong there, the way on from it, and where the disc is."""
    test_every_refusal_is_in_the_page_s_language = test_a_check_leads_to_what_it_found = None
    test_a_file_that_cannot_be_read = test_a_picture_that_cannot_be_copied = None
    test_what_fills_no_disc_is_not_measured_as_one = test_what_decides_comes_first = None

    def row(self, page, i, state):
        until(page, f"document.querySelectorAll('#queue-box .queue-item')[{i}]?.matches('.q-{state}')")
        return page.locator("#queue-box .queue-item").nth(i)

    def test_a_step_is_said_by_its_names(self):
        said = steps()
        self.assertGreater(len(said), 30)
        with sync_playwright() as p:
            page = self.page(p)
            told = page.evaluate("(l) => l.map(([step, message]) => [!!I18N.en['step_' + step], stepText({ step, message, item: 't4' })])",
                                 [[step, text] for step, text, _ in said])
            self.assertEqual([f"{at}: {text} -> {ja}" for (_, text, at), (known, ja) in zip(said, told)
                              if not known or not re.search("[ぁ-んァ-ヶ一-龠]", ja) or said_476.ENGLISH.search(ja)], [])
            for step, item, message, want in (
                    ("encode", "t1-angle2", "Encoding title 't1-angle2' in HD (12.0s)", "タイトル「Concert アングル 2」をエンコード"),
                    ("encode", "t1", "Title 't1-angle2' unchanged (cached)", "タイトル「Concert アングル 2」をエンコード"),
                    ("encode", "t1", "Encoding angle 2 of title 't1' for the web", "タイトル「Concert アングル 2」をエンコード"),
                    ("encode", "t1", "Encoding title 't1' (12.0s, 4.00 Mbit/s, 1-pass)", "タイトル「Concert」をエンコード"),
                    ("subtitles", "t1", "Rendering 1 subtitle(s) for 't1' (stream 1, en)", "「Concert」の字幕を作成"),
                    ("subtitles", "t4", "Adding the buttons over 't4'", "「Quiz」の映像の上のボタンを作成"),
                    ("menu", "second~2", "Rendering menu 'second~2'", "メニュー「second 2/2」を作成"),
                    ("menu", "main", "Making transition fade of menu 'main' button 'q'", "リンクトランジション「QUIZ」を作成"),
                    ("menu", "clip.mov", "Transition 'clip.mov' unchanged (cached)", "リンクトランジション「clip.mov」を作成"),
                    ("menu", None, "Encoding transition clip.mov for the web", "リンクトランジション「clip.mov」を作成")):
                with self.subTest(message):
                    self.assertEqual(page.evaluate("(s) => stepText(s)", {"step": step, "item": item, "message": message}), want)
            self.assertEqual(self.errors, [])

    def test_what_went_wrong_and_the_way_on(self):
        gone, other = os.path.join(self.dir, "media", "two.mp4"), os.path.join(self.top, "Play")
        os.makedirs(os.path.join(other, "media"), exist_ok=True)
        with open(os.path.join(other, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "SCHOOLPLAY", "standard": "NTSC", "aspect": "16:9"}, "titles": [{"id": "t1", "name": "First act", "source": "media/two.mp4"}]}, f)
        os.rename(gone, os.path.join(self.top, "away.mp4"))
        with sync_playwright() as p:
            page = self.page(p)
            page.evaluate("""window.webkit = { messageHandlers: { oncemoreNotify: { postMessage: (m) => (window.notes ||= []).push(JSON.parse(m).body) } } };
                window.saidSteps = new Set();
                new MutationObserver(() => { const s = document.querySelector('#queue-box .q-running .q-status'); if (s) saidSteps.add(s.textContent); }).observe(document.body, { subtree: true, childList: true })""")
            page.click("[data-lt=build]")
            page.check("#fast")
            page.click("#queue-add")
            told = self.row(page, 0, "failed").inner_text()
            for place in ("タイトル「Concert」のアングル 2", "タイトル「Quiz」の映像"):
                self.assertIn(place + " ファイルが見つかりません（media/two.mp4）。", told)
            until(page, "window.notes?.length")
            self.assertEqual(page.evaluate("window.notes"), ["MYDISC: プロジェクトに問題があります。"])
            # another project's, by its titles' numbers: the names of this one are not its
            page.evaluate("(dir) => queueAdd(dir)", other)
            row = self.row(page, 1, "failed")
            self.assertIn("タイトル「1」の映像 ファイルが見つかりません", row.inner_text())
            self.assertEqual(row.locator("[data-q-open]").inner_text(), "このプロジェクトを開く")
            page.locator("#queue-box .q-failed .path", has_text="Quiz").click()
            self.assertEqual(page.evaluate("S.sel"), {"view": "title", "id": "t4"})
            # the file is back: once more, as it was asked for
            # (the other one's is long enough to be seen while it is encoded: the queue is asked once a second)
            subprocess.run(["ffmpeg", "-v", "error", "-stream_loop", "24", "-i", os.path.join(self.top, "away.mp4"), "-c", "copy", os.path.join(other, "media", "two.mp4")], check=True)
            os.rename(os.path.join(self.top, "away.mp4"), gone)
            page.click("[data-lt=build]")
            page.locator("[data-q-again]").first.click()
            until(page, "S.queue.length === 2 && S.queue[1].dir === S.dir")
            page.locator("[data-q-again]").first.click()
            page.locator("#queue-box .q-done").nth(1).wait_for(timeout=600_000)
            self.assertEqual(page.evaluate("S.queue.map((e) => [e.dir === S.dir, e.state, e.fast, e.kind])"), [[True, "done", True, "iso"], [False, "done", True, "iso"]])
            said = " ".join(page.evaluate("[...saidSteps]"))
            self.assertRegex(said, "タイトル「(Concert|Joined|Pictures|Quiz)")
            self.assertIn("タイトル「First act」をエンコード", said)
            self.assertNotRegex(said, "「(t[1-4]|cm_|second~)")
            # where it is: this project's, and the other one's
            asked = []
            page.on("response", lambda r: asked.append((r.status, r.request.post_data_json["path"])) if "/api/reveal" in r.url else None)
            for i, output in ((0, "output/MYDISC.iso"), (1, os.path.join(other, "output", "SCHOOLPLAY.iso"))):
                for press in ("[data-q-reveal]", ".q-detail [data-seen]"):
                    with page.expect_response("**/api/reveal"):
                        self.row(page, i, "done").locator(press).click()
                self.assertEqual(asked[-2:], [(200, os.path.realpath(output) if os.path.isabs(output) else output)] * 2)
            # (and no other place of another project)
            code, _ = self.server.call("/api/reveal", "POST", {"path": os.path.join(other, "media", "two.mp4")})
            self.assertEqual(code, 403)
            self.assertEqual((self.errors, self.said), ([], []))


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestBuild(Page):
    """What a check and a build say, and where it leads."""

    def start(self, page):
        """Build pressed; the card of how it ended."""
        page.evaluate("S.job = null; S.jobEvents = []; renderSidebar()")
        page.click("#start")
        page.locator(".result-err, .result-ok").wait_for(timeout=600_000)
        return page.inner_text(".result-err, .result-ok")

    def test_a_folder_that_cannot_be_written(self):
        image, folder = os.path.join(self.dir, "letter.iso"), not_writable()
        with open(image, "wb") as f:
            f.write(b"x")
        with sync_playwright() as p:
            page = self.page(p)
            page.click("[data-lt=build]")
            for where, says in ((image, f"「{image}」はフォルダーではなくファイルです。"), (folder, f"{folder} に書き込めません。")):
                for fmt in ("dvd", "web", "mp4"):
                    with self.subTest(where, fmt=fmt):
                        if where is None:
                            self.skipTest("root, and no disk here that only reads")
                        page.fill("#outfolder", where)
                        page.keyboard.press("Tab")
                        page.select_option("#bformat", fmt)
                        told = self.start(page)
                        self.assertIn(says, told)
                        for inside in ("oncemore の中で", "Traceback", ".MYDISC"):
                            self.assertNotIn(inside, told)
            page.fill("#outfolder", "")            # (the project is the next test's too)
            page.keyboard.press("Tab")
            until(page, "!P().disc.output_folder && S.saveState === 'saved'")
            self.assertEqual(self.errors, [])

    def test_a_full_disk(self):
        # (the Rust engine reads $ONCEMORE_TEST_FREE_SPACE; the Python one's question is answered here)
        free, usage = 2_000_000, shutil._ntuple_diskusage
        for patch in (unittest.mock.patch.dict(os.environ, ONCEMORE_TEST_FREE_SPACE=str(free)),
                      *([] if test_gui.ENGINE else [unittest.mock.patch("shutil.disk_usage", lambda path: usage(0, 0, free))])):
            patch.start()
            self.addCleanup(patch.stop)
        self.server = test_gui.GuiServer(self.dir)
        self.addCleanup(self.server.close)
        os.makedirs(os.path.join(self.dir, ".oncemore-cache"), exist_ok=True)
        with sync_playwright() as p:
            page = self.page(p)
            page.click("[data-lt=build]")
            told = self.start(page)
            self.assertRegex(told, re.escape(f"空き容量が足りません。{os.path.realpath(self.dir)}") + r"(/output)? のあるディスクに約[\d.]+ MiB必要ですが、空きは1.9 MiBです。")
            self.assertIn("ゴミ箱を空にする", told)
            self.assertNotRegex(told, r"/\.|Trash")
            # a file brought in: the same sentence
            page.evaluate("void uploadFiles([new File([new Uint8Array(3e6)], 'big.mp4')])")
            until(page, "!Object.keys(S.uploads).length")
            self.assertEqual(self.said, [f"空き容量が足りません。{os.path.realpath(self.dir)}/media のあるディスクに約2.9 MiB必要ですが、空きは1.9 MiBです。"])
            self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
