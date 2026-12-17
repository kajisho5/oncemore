"""What a first-time user ran into (DECISIONS §193): the names dialog's
buttons below the fold of a small window; a Japanese disc name giving
`2026.iso`; chapter-menu labels cut to the same text; a recording shot
upright stretched to the frame; chapter commands greyed without a reason;
the last picture of the timeline's strip broken."""

import copy
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from fractions import Fraction
from types import SimpleNamespace
from unittest import mock

from oncemore import bluray, build, encode, web
from oncemore import project as P
from oncemore.project import build_project
from oncemore.scaffold import sample_project

from .helpers import ROOT, have, run_cli
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

VIRTUAL = "/virtual/project.oncemore.json"


# -- 2. the image named after the disc as written ---------------------------

class TestOutputName(unittest.TestCase):
    def name(self, label):
        data = sample_project()
        data["disc"]["label"] = label
        return P.output_name(build_project(data, VIRTUAL, check_files=False).disc)

    def test_names(self):
        self.assertEqual(self.name("さくら幼稚園 発表会 2026"), "さくら幼稚園 発表会 2026")
        self.assertEqual(self.name("Café Noël"), "Café Noël")
        # (what a file name on macOS cannot hold)
        self.assertEqual(self.name("発表会 1/2: 午前"), "発表会 1_2_ 午前")
        self.assertEqual(self.name(".発表会."), "発表会")
        # as before: a label of A-Z 0-9 _, one in plain letters, one no disc name holds
        self.assertEqual(self.name("SAMPLE_DISC"), "SAMPLE_DISC")
        self.assertEqual(self.name("Sakura 2026"), "SAKURA_2026")
        self.assertEqual(self.name("さくら" * 11 + " 2026"), "2026")
        # (an emoji is left out of the name and the rest kept, §361: it was "2026")
        self.assertEqual(self.name("発表会 \U0001F483 2026"), "発表会 2026")

    def test_the_label_is_unchanged(self):
        data = sample_project()
        data["disc"]["label"] = "さくら幼稚園 2026"
        disc = build_project(data, VIRTUAL, check_files=False).disc
        self.assertEqual((disc.label, disc.name), ("2026", "さくら幼稚園 2026"))

    def paths(self, label):
        d = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-u166-"))
        self.addCleanup(shutil.rmtree, d, True)
        s = GuiServer(d)
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {"sample": True})
        with open(os.path.join(d, "project.oncemore.json"), encoding="utf-8") as f:
            data = json.load(f)
        data["disc"]["label"] = label
        self.assertEqual(s.call("/api/project", "PUT", {"project": data})[0], 200)
        got = []

        def fake(project, out, rep, **k):
            got.append(os.path.relpath(out, d))
            return {"iso": out}
        with mock.patch.object(build, "build_iso", fake), \
                mock.patch.object(build, "build", fake), \
                mock.patch.object(build, "build_bluray", fake), \
                mock.patch.object(build, "build_bluray_iso", fake), \
                mock.patch.object(web, "build_web", fake):
            for kind, fmt in (("iso", None), ("folder", None), ("iso", "bluray"),
                              ("folder", "bluray"), ("folder", "web")):
                job = s.app.start_build(kind, True, fmt=fmt)
                job.thread.join(60)
                self.assertTrue(job.ok, (kind, fmt))
        return got

    def test_the_app_names_the_image_after_the_disc(self):
        n = "さくら幼稚園 発表会 2026"
        self.assertEqual(self.paths(n), [
            f"output/{n}.iso", f"output/{n}", f"output/{n}_BD.iso", f"output/{n}_BD",
            f"output/{n}_web"])

    def test_a_plain_label_as_before(self):
        self.assertEqual(self.paths("SAMPLE_DISC"), [
            "output/SAMPLE_DISC.iso", "output/SAMPLE_DISC", "output/SAMPLE_DISC_BD.iso",
            "output/SAMPLE_DISC_BD", "output/SAMPLE_DISC_web"])


# -- 3. chapter-menu labels cut to the same text ----------------------------

CLASSES = ["ひよこ組", "うさぎ組", "ひつじ組", "ぱんだ組", "きりん組", "こあら組"]


def chapter_project(names, per_page=6):
    data = sample_project()
    t = data["titles"][0]
    t["chapters"] = [{"time": i * 3, "name": n} for i, n in enumerate(names)]
    t["auto_chapter_menu"] = dict(t["auto_chapter_menu"], chapters_per_page=per_page)
    return data


def chapter_labels(data):
    proj = build_project(data, VIRTUAL, check_files=False)
    return [[b.label for b in m.buttons if b.id.startswith("ch")]
            for m in proj.menus if m.id.startswith("chapters")], proj


class TestLabelsApart(unittest.TestCase):
    def test_names_cut_to_the_same_label_keep_their_ends(self):
        names = [f"第12回 さくら幼稚園 発表会 {c}" for c in CLASSES]
        (page,), proj = chapter_labels(chapter_project(names))
        # (as it was: every label the same)
        w = P.chapter_grid(6, proj.disc.width, proj.disc.height)["label_w"]
        self.assertEqual(len({P._fit_label(n, w, 22, proj.disc) for n in names}), 1)
        self.assertEqual(len(set(page)), 6, page)
        for label, c in zip(page, CLASSES):
            self.assertTrue(label.startswith("第12") and label.endswith("..." + c), label)
            self.assertLessEqual(P._label_width(label, 22, proj.disc), w, label)

    def test_only_the_labels_that_were_the_same(self):
        names = ["はじめのことば", "A very long English name of an act number one",
                 "A very long English name of an act number two",
                 "第12回 さくら幼稚園 発表会 そのほかの長い長い名前", "おわりのことば",
                 "Another name too long for its picture's width"]
        (page,), proj = chapter_labels(chapter_project(names))
        w = P.chapter_grid(6, proj.disc.width, proj.disc.height)["label_w"]
        plain = [P._fit_label(n, w, 22, proj.disc) for n in names]
        self.assertEqual([page[0], page[3], page[4], page[5]],
                         [plain[0], plain[3], plain[4], plain[5]])
        self.assertTrue(page[3].endswith("...") and page[5].endswith("..."))
        self.assertTrue(page[1].endswith("...one") and page[2].endswith("...two"), page)

    def test_the_same_name_twice_and_other_pages(self):
        # (one name twice says the same twice; names on different pages are
        # not on one screen, and stay as they were cut)
        long = "第12回 さくら幼稚園 発表会 ひよこ組"
        pages, _ = chapter_labels(chapter_project([long, long], per_page=6))
        self.assertEqual(len(set(pages[0])), 1)
        self.assertTrue(pages[0][0].endswith("..."))
        names = [f"第12回 さくら幼稚園 発表会 {c}" for c in CLASSES[:2]]
        pages, _ = chapter_labels(chapter_project([names[0]] + ["a"] * 5 + [names[1]]))
        self.assertEqual(pages[0][0], pages[1][0])

    def test_labels_that_fit_give_the_menus_as_before(self):
        """The menus of projects whose labels are not cut to the same text,
        with the new cut and with the cut as it was (each label by itself):
        the same objects, so the same pictures."""
        def as_before(texts, width, size, disc, lines=1):
            return [P._label_lines(t, width, size, disc, lines) for t in texts]
        used = []
        real = P._fit_apart
        scenarios = [sample_project(),
                     chapter_project(["Opening", "Team 1", "Team 2", "Finale"]),
                     chapter_project(["はじめのことば", "ひよこ組 おゆうぎ", "うさぎ組 合奏",
                                      "A long name that is cut but like no other one here",
                                      "おわりのことば"])]
        for data in scenarios:
            with mock.patch.object(P, "_fit_apart",
                                   lambda *a: (used.append(1), real(*a))[1]):
                now = build_project(copy.deepcopy(data), VIRTUAL, check_files=False)
            with mock.patch.object(P, "_fit_apart", as_before):
                was = build_project(copy.deepcopy(data), VIRTUAL, check_files=False)
            self.assertEqual(now.menus, was.menus)
            self.assertEqual(now.titles, was.titles)
        self.assertGreaterEqual(len(used), 3)        # (the new cut was the one used)


# -- 4. a recording shot upright --------------------------------------------

def circle_clip(path, rotation=None):
    """Two seconds of a white circle (a sixth of the width its radius) on
    black, 640x360 as stored; with `rotation`, turned by its metadata."""
    plain = path if rotation is None else path + ".plain.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=black:s=640x360:r=30:d=2,"
                    "geq=lum='if(lt(hypot(X-320,Y-180),60),235,16)':cb=128:cr=128",
                    "-f", "lavfi", "-i", "sine=d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", plain], check=True)
    if rotation is not None:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", str(rotation),
                        "-i", plain, "-c", "copy", path], check=True)
        os.remove(plain)


def white_box(path):
    """(frame width, height, the white part's width and height as shown, in
    the frame's rows) of the picture one second into a built stream."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,display_aspect_ratio", "-of", "csv=p=0", path],
                       capture_output=True, text=True, check=True).stdout.split()[0].split(",")
    w, h = int(r[0]), int(r[1])
    a, b = (int(x) for x in r[2].split(":"))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1", "-i", path, "-frames:v", "1",
                          "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"],
                         capture_output=True, check=True).stdout
    rows = [y for y in range(h) if max(raw[y * w:(y + 1) * w]) > 128]
    cols = [x for x in range(w) if max(raw[x:w * h:w]) > 128]
    par = (a / b) * h / w
    return w, h, (cols[-1] - cols[0] + 1) * par, rows[-1] - rows[0] + 1


@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestUprightRecording(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-u166-rot-")
        os.makedirs(os.path.join(cls.tmp, "media"))
        cls.clip = os.path.join(cls.tmp, "media", "upright.mp4")
        circle_clip(cls.clip, 90)
        cls.flat = os.path.join(cls.tmp, "media", "flat.mp4")
        circle_clip(cls.flat)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def test_probe_gives_the_picture_as_shown(self):
        info = encode.probe(self.clip)
        self.assertEqual((info["width"], info["height"], info["sar"]), (360, 640, 1))
        self.assertIn(info["rotation"], (90, 270))
        flat = encode.probe(self.flat)
        self.assertEqual((flat["width"], flat["height"]), (640, 360))
        self.assertNotIn("rotation", flat)          # (nothing new for a recording not turned)

    def test_rotation_read_both_ways(self):
        self.assertEqual(encode._rotation({"side_data_list": [{"rotation": -90}]}), 90)
        self.assertEqual(encode._rotation({"side_data_list": [{"rotation": 90}]}), 270)
        self.assertEqual(encode._rotation({"side_data_list": [{"rotation": "-180"}]}), 180)
        self.assertEqual(encode._rotation({"tags": {"rotate": "90"}}), 90)
        self.assertEqual(encode._rotation({"tags": {"rotate": "270"}}), 270)
        self.assertEqual(encode._rotation({"tags": {"rotate": "0"}}), 0)
        self.assertEqual(encode._rotation({"side_data_list": [{"side_data_type": "x"}]}), 0)
        self.assertEqual(encode._rotation({"side_data_list": [{"rotation": 12}]}), 0)
        self.assertEqual(encode._rotation({}), 0)

    def test_pixels_not_square_turn_too(self):
        stream = {"codec_type": "video", "width": 720, "height": 480,
                  "sample_aspect_ratio": "32:27", "avg_frame_rate": "30/1",
                  "side_data_list": [{"rotation": -90}]}
        out = mock.Mock(returncode=0, stdout=json.dumps({"streams": [stream],
                                                         "format": {"duration": "2"}}))
        with mock.patch.object(subprocess, "run", return_value=out):
            info = encode.probe("x.mov")
        self.assertEqual((info["width"], info["height"], info["sar"]),
                         (480, 720, Fraction(27, 32)))

    def test_a_turned_picture_is_never_copied(self):
        disc = build_project(sample_project(), VIRTUAL, check_files=False).disc
        ok = {"codec": "mpeg2video", "pix_fmt": "yuv420p", "width": 720, "height": 480,
              "sar": Fraction(32, 27), "fps": Fraction(30000, 1001), "gop": 15}
        self.assertEqual(encode.dvd_compliance(ok, disc), [])
        self.assertIn("turned 180", " ".join(encode.dvd_compliance(dict(ok, rotation=180), disc)))
        hd = {"codec": "h264", "profile": "High", "level": 40, "pix_fmt": "yuv420p",
              "width": 1920, "height": 1080, "sar": 1, "fps": Fraction(24000, 1001), "gop": 24}
        bd = SimpleNamespace(bluray=None, standard="NTSC")
        with mock.patch.object(bluray, "frame_size", lambda d: (1920, 1080)):
            self.assertEqual(bluray.copy_compliance(hd, (24000, 1001), bd), [])
            self.assertIn("turned 180", " ".join(
                bluray.copy_compliance(dict(hd, rotation=180), (24000, 1001), bd)))

    def build(self, fmt, fit=None, source="media/upright.mp4"):
        title = {"id": "t1", "source": source, "end_action": "stop"}
        if fit:
            title["fit"] = fit
        with open(os.path.join(self.tmp, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "UPRIGHT", "standard": "NTSC",
                                              "aspect": "16:9", "first_play": "title:t1"},
                       "titles": [title]}, f)
        out = os.path.join(self.tmp, f"out-{fmt}-{fit}")
        rc, so, se = run_cli("build", self.tmp, "-o", out, "--format", fmt, "--fast")
        self.assertEqual(rc, 0, so + se)
        return os.path.join(out, "VIDEO_TS", "VTS_01_1.VOB") if fmt == "dvd" else \
            os.path.join(out, "BDMV", "STREAM", "00001.m2ts")

    def check_fit(self, fmt):
        w, h, cw, ch = white_box(self.build(fmt))
        # the circle is round (it was more than three times as wide as high),
        # and a third of the picture's width, which is 9/16 of the frame's height
        self.assertAlmostEqual(cw / ch, 1.0, delta=0.06)
        self.assertAlmostEqual(ch / h, 9 / 16 / 3, delta=0.02)

    def test_dvd_pillarboxed(self):
        self.check_fit("dvd")

    def test_bluray_pillarboxed(self):
        self.check_fit("bluray")

    def test_fill_fills_the_width(self):
        for fmt in ("dvd", "bluray"):
            w, h, cw, ch = white_box(self.build(fmt, "fill"))
            self.assertAlmostEqual(cw / ch, 1.0, delta=0.06, msg=fmt)
            # (a third of the frame's width, shown: 16/9 of the height over three)
            self.assertAlmostEqual(cw / h, 16 / 9 / 3, delta=0.03, msg=fmt)

    def test_a_recording_not_turned_as_before(self):
        w, h, cw, ch = white_box(self.build("dvd", source="media/flat.mp4"))
        self.assertAlmostEqual(cw / ch, 1.0, delta=0.06)
        self.assertAlmostEqual(ch / h, 1 / 3, delta=0.02)


# -- 6. the last picture of the timeline's strip ----------------------------

@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestFrameAtTheEnd(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-u166-frame-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        os.makedirs(os.path.join(self.dir, "media"))
        # the sound a second longer than the picture, as recordings often are
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=320x180:r=25:d=2", "-f", "lavfi", "-i", "sine=d=3",
                        "-c:v", "mpeg4", "-c:a", "aac",
                        os.path.join(self.dir, "media", "show.mp4")], check=True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)

    def frame(self, t):
        return self.s.call(f"/api/frame?path=media/show.mp4&t={t}&w=160")

    def test_a_time_after_the_last_picture_gives_the_last(self):
        length = self.s.call("/api/probe?path=media/show.mp4")[1]["duration"]
        self.assertGreater(length, 2.5)
        code, last = self.frame(1.96)
        self.assertEqual(code, 200)
        self.assertEqual(last[:2], b"\xff\xd8")
        # (as the strip asks: just before the file's end; the end; beyond it)
        for t in (f"{length - 0.05:.2f}", f"{length:.2f}", "60"):
            code, data = self.frame(t)
            self.assertEqual(code, 200, (t, data))
            self.assertEqual(data[:2], b"\xff\xd8", t)
            self.assertEqual(data, last, t)        # (the last picture there is)

    def test_a_time_in_the_recording_as_before(self):
        code, a = self.frame(0)
        code2, b = self.frame(1)
        self.assertEqual((code, code2), (200, 200))
        self.assertNotEqual(a, b)

    def test_no_picture_at_all_is_still_refused(self):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=1",
                        os.path.join(self.dir, "media", "sound.wav")], check=True)
        self.assertEqual(self.s.call("/api/frame?path=media/sound.wav&t=0.5")[0], 422)
        self.assertEqual(self.s.call("/api/frame?path=media/sound.wav&t=0")[0], 422)


# -- 1 and 5. the app ---------------------------------------------------------

class TestStrings(unittest.TestCase):
    def test_the_mac_menu_says_why(self):
        with open(os.path.join(ROOT, "macos", "Oncemore", "main.swift"), encoding="utf-8") as f:
            swift = f.read()
        self.assertIn('item.toolTip = why', swift)
        self.assertIn('d["why"] as? String', swift)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-u166-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def open(self, p, view, size, locale="ja-JP"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport=size, locale=locale)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors

    SEEN = """(id) => { const b = document.querySelector(id), r = b.getBoundingClientRect();
        const at = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return { top: r.top, bottom: r.bottom, left: r.left, right: r.right,
                 hit: at === b || b.contains(at), w: innerWidth, h: innerHeight }; }"""

    def test_names_dialog_buttons_in_a_small_window(self):
        with sync_playwright() as p:
            for locale in ("ja-JP", "en-US"):
                browser, page, errors = self.open(
                    p, ".nav-item[data-view=title][data-id=t1]",
                    {"width": 1280, "height": 720}, locale)
                page.evaluate("() => window.oncemoreCommand('chapters_list')")
                page.wait_for_selector("#nl-ok")

                def seen():
                    for b in ("#nl-find", "#nl-ok"):
                        r = page.evaluate(self.SEEN, b)
                        self.assertTrue(r["hit"], (locale, b, r))
                        self.assertGreaterEqual(r["top"], 0, (locale, b))
                        self.assertLessEqual(r["bottom"], r["h"], (locale, b, r))
                        self.assertGreaterEqual(r["left"], 0)
                        self.assertLessEqual(r["right"], r["w"])
                seen()
                # the fields are longer than the window, and scroll under the buttons
                more = page.evaluate("""() => { const s = document.querySelector('#modal .dlg-scroll');
                    const more = s.scrollHeight - s.clientHeight; s.scrollTop = s.scrollHeight; return more; }""")
                self.assertGreater(more, 50, locale)
                seen()
                # the look of the menu opened, the longest the dialog gets
                page.evaluate("() => { document.querySelector('#nl-look').open = true; }")
                seen()
                self.assertTrue(page.evaluate(
                    "() => document.querySelector('#modal .modal-card').getBoundingClientRect().bottom <= innerHeight"))
                # another dialog after it is as dialogs were
                page.evaluate("() => { closeModal(); window.oncemoreCommand('about'); }")
                self.assertFalse(page.evaluate(
                    "() => document.querySelector('#modal .modal-card').classList.contains('fixed-buttons')"))
                self.assertEqual(errors, [])
                browser.close()

    WHY = """() => Object.fromEntries([...document.querySelectorAll('.popup.from-bar button')]
        .map((b) => [b.querySelector('.lbl').textContent, [b.disabled, b.getAttribute('title')]]))"""

    def test_greyed_chapter_commands_say_why(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]",
                                              {"width": 1280, "height": 720})
            page.click("#menubar [data-mb='4']")              # タイムライン, a menu open
            page.locator(".popup.from-bar").wait_for()
            items = page.evaluate(self.WHY)
            why = "先にタイムラインを開いてください（「タイムライン」タブ）。"
            for label in ("再生位置にチャプターを追加", "一定間隔でチャプターポイントを追加…",
                          "シーンチェンジにチャプターポイントを追加…", "名前のリストからチャプターを追加…",
                          "ソースのチャプターマーカーを読み込む", "すべてのチャプターポイントを消去",
                          "再生ヘッドの位置をポスターフレームに設定", "前のチャプター", "次のチャプター"):
                self.assertEqual(items[label], [True, why], label)
            # a command that can be used says nothing
            self.assertEqual(items["新規プレイリスト"], [False, None])
            # the Mac app's menu bar is told the same
            spec = page.evaluate("() => window.oncemoreMenuSpec()")
            tl = {x["id"]: x for x in spec[4]["items"] if x != "-"}
            self.assertEqual(tl["chapters_list"]["why"], why)
            self.assertNotIn("why", tl["new_playlist"])
            page.keyboard.press("Escape")
            # a timeline open: the commands can be used, but for clearing the one chapter
            page.click(".nav-item[data-view=title][data-id=t2]")
            page.evaluate("() => commit((p) => { p.titles[1].chapters = ['00:00:00']; })")
            page.click("#menubar [data-mb='4']")
            page.locator(".popup.from-bar").wait_for()
            items = page.evaluate(self.WHY)
            self.assertEqual(items["名前のリストからチャプターを追加…"], [False, None])
            self.assertEqual(items["すべてのチャプターポイントを消去"],
                             [True, "このタイムラインには消去するチャプターポイントがありません。"])
            page.keyboard.press("Escape")
            # a slideshow, and in English
            page.evaluate("() => window.oncemoreCommand('language')")
            page.evaluate("() => window.oncemoreCommand('new_slideshow')")
            page.wait_for_timeout(300)
            self.assertTrue(page.evaluate("() => !!curTitle().slideshow"))
            page.click("#menubar [data-mb='4']")
            page.locator(".popup.from-bar").wait_for()
            items = page.evaluate(self.WHY)
            self.assertEqual(items["Add chapters from a list of names…"],
                             [True, "Not for a slideshow, whose chapters are its slides."])
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
