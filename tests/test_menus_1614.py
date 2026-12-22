"""A stage videographer's report on 1.6.13 (DECISIONS §225-§229): the first
name at the first play of the jingle, a jingle file chosen from the disk,
the chapter menu's settings shown before its box is ticked, labels down to
size 6, and the label frames of a page the same height, or none."""

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from oncemore import menu as menu_mod
from oncemore import project as P
from oncemore import silencechapters as sc
from oncemore.errors import OncemoreError, ProjectError
from oncemore.scaffold import sample_project

from .helpers import have

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# (three plays of a 4 s jingle in a 60 s recording, the first act's too)
PLAYS = [(10.0, 0.9), (30.0, 0.9), (50.0, 0.9)]


def planned(names, **kw):
    with mock.patch.object(sc, "marker_plays", return_value=(PLAYS, 4.0, 60.0)):
        return sc.plan("/r.mp4", names, marker="/j.wav", **kw)


class TestFirstAtPlay(unittest.TestCase):
    """§225: the first name at the first play; the part before it a chapter
    with no name and no button."""

    def test_names_from_the_first_play(self):
        r = planned(["A", "B", "C"], first_at_play=True)
        self.assertEqual(r["chapters"], [10.0, 30.0, 50.0])
        self.assertEqual(r["names"], ["A", "B", "C"])
        self.assertTrue(r["head"])
        # (without it the recording's start is the first name's: 4 parts)
        with self.assertRaises(OncemoreError) as cm:
            planned(["A", "B", "C"])
        self.assertIn("3 name(s) but 4 part(s)", cm.exception.message)
        self.assertFalse(planned(["A", "B", "C", "D"])["head"])

    def test_mismatch_says_it(self):
        with self.assertRaises(OncemoreError) as cm:
            planned(["A", "B", "C", "D"], first_at_play=True)
        e = cm.exception
        self.assertIn("4 name(s), the first at the first play but 3 part(s)", e.message)
        self.assertIn("the part before the first play has no name", e.hint)
        self.assertEqual((e.details["expected"], e.details["first_at_play"]), (4, True))

    def test_with_no_attack(self):
        # (the first act itself without the jingle: it can be marked now,
        # and is placed by hand like any marked act)
        r = planned(["A", "B", "C", "D"], first_at_play=True, no_attack=[0])
        self.assertEqual(r["names"], ["B", "C", "D"])
        self.assertEqual(r["unplaced"], [{"index": 0, "name": "A"}])
        r = planned(["A", "B", "C", "D", "E"], first_at_play=True, no_attack=[2, 4])
        self.assertEqual((r["chapters"], r["names"]), ([10.0, 30.0, 50.0], ["A", "B", "D"]))
        # (without the option the first name is still the recording start)
        with self.assertRaises(OncemoreError):
            planned(["A", "B", "C", "D"], no_attack=[0])
        with self.assertRaises(OncemoreError) as cm:
            planned(["A", "B"], first_at_play=True, no_attack=[0, 1])
        self.assertIn("every name", cm.exception.message)

    def test_the_jingle_ways_only(self):
        with mock.patch.object(sc, "silences", return_value=([(20.0, 26.0)], 60.0)):
            with self.assertRaises(OncemoreError) as cm:
                sc.plan("/r.mp4", ["A", "B"], first_at_play=True)
        self.assertIn("jingle", cm.exception.message)

    def test_written(self):
        data = sample_project()
        r = planned(["Alpha", "Bravo", "Charlie"], first_at_play=True)
        sc.apply(data, "t1", r)
        t1 = data["titles"][0]
        self.assertEqual(t1["chapters"], [{"time": 0.0}, {"time": 10.0, "name": "Alpha"},
                                          {"time": 30.0, "name": "Bravo"},
                                          {"time": 50.0, "name": "Charlie"}])
        page = next(m for m in data["menus"] if m["id"] == r["menu_id"])
        acts = [(b["label"], b["action"]) for b in page["buttons"] if b["id"].startswith("act")]
        self.assertEqual(acts, [("01  Alpha", "chapter:t1:2"), ("02  Bravo", "chapter:t1:3"),
                                ("03  Charlie", "chapter:t1:4")])
        p = P.build_project(data, "/virtual/p.json", check_files=False)
        self.assertEqual(p.title("t1").chapter_names[:2], [None, "Alpha"])
        # (chapters only: the same chapters, no page)
        d2 = sample_project()
        sc.apply(d2, "t1", planned(["Alpha", "Bravo", "Charlie"], first_at_play=True),
                 names_menu=False)
        self.assertEqual(d2["titles"][0]["chapters"][0], {"time": 0.0})

    def test_cli_and_mcp_take_it(self):
        from oncemore.cli import make_parser
        args = make_parser().parse_args(["chapters", "p", "--names", "n.csv", "--marker",
                                         "j.wav", "--first-at-play"])
        self.assertTrue(args.first_at_play)
        with open(os.path.join(ROOT, "oncemore", "mcp.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn('"first_at_play": {"type": "boolean"', src)
        self.assertIn('first_at_play=bool(args.get("first_at_play"))', src)

    def test_server(self):
        from .test_gui import GuiServer
        d = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-1614-"))
        self.addCleanup(shutil.rmtree, d, True)
        s = GuiServer(d)
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {"sample": True})
        data = s.call("/api/state")[1]["project"]
        src = data["titles"][0]["source"]
        body = {"project": data, "title": "t1", "names": ["A", "B", "C"], "marker": src,
                "first_at_play": True}
        with mock.patch.object(sc, "marker_plays", return_value=(PLAYS, 4.0, 60.0)), \
                mock.patch.object(sc, "_check_sound", return_value=None):
            code, r = s.call("/api/chapters_plan", "POST", body)
            self.assertEqual(code, 200, r)
            self.assertTrue(r["head"])
            self.assertEqual([c.get("name") for c in r["chapters"]], [None, "A", "B", "C"])
            code, r = s.call("/api/chapters_plan", "POST", dict(body, first_at_play="yes"))
            self.assertEqual(code, 400, r)


def chaptered(names, **spec):
    d = sample_project()
    t = d["titles"][0]
    t["chapters"] = [{"time": float(60 * i), "name": n} for i, n in enumerate(names)]
    t["auto_chapter_menu"] = dict({"id": "chapters", "back": "menu:main"}, **spec)
    return d


class TestLabelSize(unittest.TestCase):
    """§228: labels down to 6."""

    def test_six(self):
        p = P.build_project(chaptered(["A", "B"], label_size=6), "/virtual/p.json",
                            check_files=False)
        self.assertEqual({b.size for b in p.menu("chapters").buttons if b.thumb}, {6})
        with self.assertRaises(ProjectError):
            P.build_project(chaptered(["A", "B"], label_size=1), "/virtual/p.json",
                            check_files=False)

    def test_schemas(self):
        for rel in ("schema/project.schema.json", "oncemore/project.schema.json"):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                props = json.load(f)["$defs"]["chapter_menu"]["properties"]
            self.assertEqual(props["label_size"]["minimum"], 2, rel)
            self.assertEqual(props["label_frame"]["enum"], ["even", "fit", "none"], rel)


LONG = ["Momoiro Dance Club Senior Team", "Kids", "Jazz Seniors Advanced Class Two",
        "Tap", "Hip Hop Juniors Saturday Group", "Ballet"]


@unittest.skipUnless(have("ffmpeg"), "ffmpeg")
class TestLabelFrames(unittest.TestCase):
    """§229: the label frames of a page the same height, or none."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-1614-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def frames(self, data):
        p = P.build_project(data, os.path.join(self.dir, "project.oncemore.json"),
                            check_files=False)
        m = p.menu("chapters")
        geoms = menu_mod.MenuBuilder(p, self.dir).layout(m)
        out = {}
        for g, b in zip(geoms, m.buttons):
            if not b.thumb:
                continue
            t = b.thumb
            pic = min(4, g.stroke + 1)
            thumb = (t.x - pic, t.y - pic, t.x + t.w + pic, t.y + t.h + pic)
            out[b.id] = (b, [tuple(s[1]) for s in g.shape
                             if not isinstance(s, menu_mod.png4.Mask) and s[0] == "frame"
                             and tuple(s[1]) != thumb], g)
        return m, out

    def test_even_when_labels_wrap(self):
        m, out = self.frames(chaptered(LONG, chapters_per_page=3))
        self.assertTrue(m.even_frames)
        self.assertTrue(any("\n" in b.label for b, _, _ in out.values()))
        reach = {(f[0][1] - b.y, f[0][3] - b.y) for b, f, _ in out.values()}
        self.assertEqual(len(reach), 1, reach)
        # (fitted, as 1.6.13 drew them: not the same)
        m, out = self.frames(chaptered(LONG, chapters_per_page=3, label_frame="fit"))
        self.assertFalse(m.even_frames)
        self.assertGreater(len({f[0][3] - f[0][1] for _, f, _ in out.values()}), 1)

    def test_one_line_unchanged(self):
        m, _ = self.frames(chaptered(["A", "B", "C"]))
        self.assertFalse(m.even_frames)
        self.assertTrue(all(b.highlight == "frame" for b in m.buttons if b.thumb))

    def test_none(self):
        m, out = self.frames(chaptered(LONG, label_frame="none"))
        for b, frames, g in out.values():
            self.assertEqual(b.highlight, "shape")
            # (no frame round the label or the picture: the letters show it)
            self.assertFalse([s for s in g.shape if not isinstance(s, menu_mod.png4.Mask)])
            self.assertTrue([s for s in g.shape if isinstance(s, menu_mod.png4.Mask)])


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class TestDocs(unittest.TestCase):
    def test_readmes_and_decisions(self):
        en, ja, dec = _read("README.md"), _read("README.ja.md"), _read("docs/DECISIONS.md")
        for n in range(225, 230):
            self.assertIn(f"## {n}. ", dec)
        self.assertIn("--first-at-play", en)
        self.assertIn("--first-at-play", ja)
        self.assertIn("label_frame", en)
        self.assertIn("label_frame", ja)

    def test_manual(self):
        # (the in-app manual names each new control by its label; the
        # labels' frame is in "how the selected chapter is shown" since §393)
        en = _read("oncemore/gui/static/manual-en.md")
        ja = _read("oncemore/gui/static/manual-ja.md")
        for word in ("**No attack**", "The first name is at the first play of the jingle",
                     "**Choose a file…**", "**How the selected chapter is shown**", "the label size, 2 or more"):
            self.assertIn(word, en)
        for word in ("**アタックなし**", "最初の名前を、最初にジングルが流れたところに置く",
                     "**ファイルを選ぶ…**", "**選んでいるチャプターの示し方**", "ラベルの文字サイズ（2 以上）"):
            self.assertIn(word, ja)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp(unittest.TestCase):
    def setUp(self):
        from .test_gui import GuiServer
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-1614-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def open(self, p):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
        return browser, page, errors

    def until(self, page, test, what):
        for _ in range(150):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def test_names_dialog(self):
        jingle = os.path.join(self.dir, "outside", "jingle.wav")
        os.makedirs(os.path.dirname(jingle))
        shutil.copy(os.path.join(self.dir, "media", os.listdir(os.path.join(self.dir, "media"))[0]),
                    jingle)
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            # (the dialog's Detect answered here: the body it sends is kept)
            page.evaluate("""() => { const real = window.api; window.sentPlan = null;
                window.api = async (url, o) => { if (url === '/api/chapters_plan') {
                  window.sentPlan = o.body;
                  return {project: o.body.project, menu_id: 'program', head: true, unplaced: [],
                          chapters: [{time: 0}, {time: 10, name: 'A'}, {time: 30, name: 'B'}],
                          effects: []}; }
                  return real(url, o); }; }""")
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.wait_for_selector("#nl-names")
            page.fill("#nl-names", "A\nB")
            page.select_option("#nl-by", "marker")
            self.assertTrue(page.is_visible("#nl-first-at-play"))
            # (the first name's "no attack" opens with the option)
            self.assertTrue(page.is_disabled("[data-nlmark='0']"))
            page.check("#nl-first-at-play")
            self.assertFalse(page.is_disabled("[data-nlmark='0']"))
            # N2: a file from anywhere on the disk, imported and chosen
            with page.expect_file_chooser() as fc:
                page.click("#nl-sound-choose")
            fc.value.set_files(jingle)
            self.until(page, lambda: page.eval_on_selector("#nl-sound", "e => e.value")
                       == "media/jingle.wav", "the jingle not chosen")
            self.assertTrue(os.path.isfile(os.path.join(self.dir, "media", "jingle.wav")))
            page.click("#nl-find")
            page.wait_for_selector("#nl-preview pre")
            sent = page.evaluate("window.sentPlan")
            self.assertEqual((sent["first_at_play"], sent["marker"]), (True, "media/jingle.wav"))
            self.assertIn("最初のジングルより前：名前とボタンなし", page.inner_text("#nl-preview"))
            # (the silence way: no such option)
            page.select_option("#nl-by", "silence")
            self.assertFalse(page.is_visible("#nl-first-at-play"))
            self.assertEqual(errors, [])
            browser.close()

    def test_chapter_menu_settings(self):
        data = self.project()
        data["titles"][0].pop("auto_chapter_menu", None)
        self.s.call("/api/project", "PUT", {"project": data})
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            # N3: the settings are there with the box unticked, greyed
            page.wait_for_selector("#cm-settings")
            self.assertTrue(page.is_visible("[data-cmn=chapters_per_page]"))
            self.assertTrue(page.is_disabled("[data-cmn=label_size]"))
            self.assertTrue(page.is_visible("#cm-off-hint"))
            page.check("#cm-on")
            self.until(page, lambda: not page.is_disabled("[data-cmn=label_size]"),
                       "the settings stay greyed")
            # N4: six, not brought up to ten
            self.assertEqual(page.get_attribute("[data-cmn=label_size]", "min"), "2")
            page.fill("[data-cmn=label_size]", "6")
            page.press("[data-cmn=label_size]", "Tab")
            cm = lambda: self.project()["titles"][0].get("auto_chapter_menu")
            self.until(page, lambda: isinstance(cm(), dict) and cm().get("label_size") == 6,
                       "label size 6 not kept")
            # N5: no frame (label_frame, in "how the selected chapter is
            # shown" since §393)
            page.select_option("#cm-selection", "none")
            self.until(page, lambda: self.project()["titles"][0]["auto_chapter_menu"]
                       .get("label_frame") == "none", "label_frame not kept")
            page.select_option("#cm-selection", "auto")
            self.until(page, lambda: "label_frame" not in self.project()["titles"][0]
                       ["auto_chapter_menu"], "automatic is the default, no key")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
