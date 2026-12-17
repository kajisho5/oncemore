"""A case insert and a disc label to print (DECISIONS §239): PDF files at
their real sizes in exports/, made from the project's name, its first
menu's picture and its titles and chapters, Japanese included; the
command, the app's export and its File menu."""

import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from oncemore import cli, printables, tools
from oncemore.project import load_project
from oncemore.scaffold import sample_project

from .helpers import have
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

TOOLS_OK = have("ffmpeg", "ffprobe") and tools.has_drawtext()
MM = 72 / 25.4


def make_project(folder, fmt="dvd"):
    """A project named in Japanese with named chapters and a menu picture."""
    os.makedirs(os.path.join(folder, "media"), exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc2=s=720x480:d=1", "-frames:v", "1",
                    os.path.join(folder, "media", "bg.png")], check=True)
    d = sample_project()
    d["disc"]["label"] = "さくら幼稚園 発表会"
    if fmt == "bluray":
        d["disc"]["format"] = "bluray"
    d["titles"] = [
        {"id": "t1", "name": "第一部",
         "chapters": [{"time": 0, "name": "開会のことば"}, {"time": 65, "name": "合唱"},
                      {"time": 3725, "name": "独奏"}]},
        {"id": "t2", "name": "第二部", "chapters": [0]},
    ]
    m = d["menus"][0]
    m["background"] = "media/bg.png"
    m["buttons"] = [{"id": "p", "label": "再生", "x": 120, "y": 220, "action": "title:t1"}]
    d["menus"] = [m]
    path = os.path.join(folder, "project.oncemore.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    return path


def pdf_parts(path):
    """(MediaBox, [(width, height, jpeg bytes)], content stream) of a
    one-page PDF as printables writes it."""
    with open(path, "rb") as f:
        data = f.read()
    assert data.startswith(b"%PDF-1.4"), data[:10]
    box = [float(x) for x in re.search(rb"/MediaBox \[([^\]]+)\]", data).group(1).split()]
    images = []
    for m in re.finditer(rb"/Width (\d+) /Height (\d+) .*?/Length (\d+) >>\nstream\n", data):
        n = int(m.group(3))
        images.append((int(m.group(1)), int(m.group(2)), data[m.end():m.end() + n]))
    content = None
    for m in re.finditer(rb"<< /Length (\d+) >>\nstream\n", data):
        content = data[m.end():m.end() + int(m.group(1))].decode("ascii")
    # the cross-reference table points at each object
    xref = int(re.search(rb"startxref\n(\d+)", data).group(1))
    assert data[xref:xref + 4] == b"xref"
    for k, off in enumerate(re.findall(rb"(\d{10}) 00000 n", data), 1):
        assert data[int(off):].startswith(f"{k} 0 obj".encode()), k
    return box, images, content


def jpeg_size(blob, folder):
    path = os.path.join(folder, "probe.jpg")
    with open(path, "wb") as f:
        f.write(blob)
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return tuple(int(x) for x in out.strip().split(","))


def dark_pixels(blob, folder, below=100):
    path = os.path.join(folder, "gray.jpg")
    with open(path, "wb") as f:
        f.write(blob)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt",
                          "gray", "-"], capture_output=True).stdout
    return sum(1 for b in raw if b < below)


@unittest.skipUnless(TOOLS_OK, "needs ffmpeg (drawtext) and ffprobe")
class TestPrintFiles(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-239-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_programme(self):
        project = load_project(make_project(self.dir), slots=True)
        self.assertEqual(printables.disc_title(project), "さくら幼稚園 発表会")
        self.assertEqual(printables.programme(project), [
            ("1. 第一部", 0), ("0:00  開会のことば", 1), ("1:05  合唱", 1),
            ("1:02:05  独奏", 1), ("2. 第二部", 0)])

    def check_jacket(self, path, case, paper=(297, 210)):
        box, images, content = pdf_parts(path)
        self.assertAlmostEqual(box[2], paper[0] * MM, places=1)
        self.assertAlmostEqual(box[3], paper[1] * MM, places=1)
        c = printables.CASES[case]
        width, height = (2 * c["panel"] + c["spine"]) * MM, c["height"] * MM
        # the cut line: the whole insert at its real size, in the middle
        m = re.search(r"([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+) re S", content)
        x, y, w, h = (float(v) for v in m.groups())
        self.assertAlmostEqual(w, width, places=1)
        self.assertAlmostEqual(h, height, places=1)
        self.assertAlmostEqual(x * 2 + w, box[2], places=1)
        # three pictures (front, back, spine) at 300 dpi, as their JPEGs are
        self.assertEqual(len(images), 3)
        want = [(printables.px(c["panel"]), printables.px(c["height"]))] * 2 \
            + [(printables.px(c["height"]), printables.px(c["spine"]))]
        self.assertEqual([(w, h) for w, h, _ in images], want)
        for w, h, blob in images:
            self.assertEqual(jpeg_size(blob, self.dir), (w, h))
        # the back (white) carries the programme in dark text, the spine the name
        self.assertGreater(dark_pixels(images[1][2], self.dir), 5000)
        self.assertGreater(dark_pixels(images[2][2], self.dir), 1000)
        return images

    def test_dvd_jacket_and_label(self):
        project = load_project(make_project(self.dir), slots=True)
        out = printables.make(project, os.path.join(self.dir, "exports"))
        self.assertEqual(sorted(out), ["jacket", "label"])
        self.assertTrue(out["jacket"].endswith("さくら幼稚園_発表会-jacket-dvd.pdf"), out)
        self.check_jacket(out["jacket"], "dvd")
        # a long programme on the back: more lines than one with no names
        box, images, content = pdf_parts(out["label"])
        self.assertAlmostEqual(box[2], 210 * MM, places=1)
        self.assertEqual(len(images), 1)
        side = printables.px(120)
        self.assertEqual(images[0][:2], (side, side))
        self.assertEqual(jpeg_size(images[0][2], self.dir), (side, side))
        # clipped to the disc and its hub, and the edge and the hole drawn
        self.assertIn("W* n", content)
        self.assertEqual(content.count(" c h "), 4)
        r = re.findall(r"([\d.]+) ([\d.]+) m ", content)
        cx = 210 * MM / 2
        radii = sorted({round(float(x) - cx, 1) for x, _ in r})
        self.assertEqual(radii, sorted({round(60 * MM, 1), round(11 * MM, 1),
                                        round(7.5 * MM, 1)}))
        if have("pdfinfo"):
            for p in out.values():
                info = subprocess.run(["pdfinfo", p], capture_output=True, text=True)
                self.assertEqual(info.returncode, 0, info.stderr)
                self.assertNotIn("Error", info.stderr)

    def test_bluray_case_and_letter_paper(self):
        project = load_project(make_project(self.dir, "bluray"), slots=True)
        out = printables.make(project, self.dir, ("jacket",), paper="letter")
        self.assertEqual(list(out), ["jacket"])
        self.assertTrue(out["jacket"].endswith("-jacket-bluray.pdf"))
        self.check_jacket(out["jacket"], "bluray", paper=(279.4, 215.9))
        # made again: a new file, the first kept
        again = printables.make(project, self.dir, ("jacket",), paper="letter")
        self.assertNotEqual(again["jacket"], out["jacket"])
        self.assertTrue(os.path.isfile(out["jacket"]))

    def test_command(self):
        path = make_project(self.dir)
        with io.StringIO() as buf:
            import contextlib
            with contextlib.redirect_stdout(buf):
                self.assertEqual(cli.main(["print-files", path, "--json"]), 0)
            lines = [json.loads(x) for x in buf.getvalue().splitlines() if x.strip()]
        files = next(x for x in lines if x.get("event") == "result")["files"]
        for kind in ("jacket", "label"):
            self.assertEqual(os.path.dirname(files[kind]), os.path.join(self.dir, "exports"))
            self.assertTrue(os.path.isfile(files[kind]))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["print-files", path, "--only", "label", "--case",
                                       "bluray", "--paper", "letter", "-o",
                                       os.path.join(self.dir, "x"), "--json"]), 0)
        self.assertEqual([n[-4:] for n in os.listdir(os.path.join(self.dir, "x"))], [".pdf"])

    def test_app_export(self):
        make_project(self.dir)
        s = GuiServer(self.dir)
        self.addCleanup(s.close)
        for kind in ("jacket", "label"):
            code, r = s.call("/api/export", "POST", {"kind": kind, "paper": "a4"})
            self.assertEqual(code, 200, r)
            self.assertTrue(r["path"].startswith("exports/") and r["path"].endswith(".pdf"), r)
            self.assertTrue(os.path.isfile(os.path.join(self.dir, r["path"])))
        code, r = s.call("/api/export", "POST", {"kind": "label", "paper": "a3"})
        self.assertEqual(code, 400, r)


@unittest.skipUnless(PLAYWRIGHT and TOOLS_OK, "needs playwright, ffmpeg and ffprobe")
class TestPrintFilesMenu(unittest.TestCase):
    def test_file_menu(self):
        from .test_gui import TestGuiBrowser
        d = tempfile.mkdtemp(prefix="oncemore-239-gui-")
        self.addCleanup(shutil.rmtree, d, True)
        make_project(d)
        s = GuiServer(d)
        self.addCleanup(s.close)
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            for locale, sub, items in (("en-US", "Print files", ["Case insert (PDF)",
                                                                 "Disc label (PDF)"]),
                                       ("ja-JP", "印刷用ファイル", ["ケースのジャケット（PDF）",
                                                              "ディスクのレーベル（PDF）"])):
                page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(f"{s.base}/#token={s.app.token}")
                page.wait_for_function("() => !!(window.oncemoreMenuSpec && S.project)",
                                       timeout=120000)
                spec = page.evaluate("() => window.oncemoreMenuSpec()")
                menu = next(x for x in spec[0]["items"] if x != "-" and x["label"] == sub)
                self.assertEqual([x["label"] for x in menu["sub"]], items)
                self.assertEqual([x["id"] for x in menu["sub"]], ["print_jacket", "print_label"])
                self.assertFalse(any(x["disabled"] for x in menu["sub"]))
                if locale == "ja-JP":
                    page.evaluate("() => runCommand('print_label')")
                    page.wait_for_selector("#ex-reveal", timeout=120000)
                    self.assertTrue(any(n.endswith("-label.pdf")
                                        for n in os.listdir(os.path.join(d, "exports"))))
                self.assertEqual(errors, [])
                page.close()
            browser.close()


if __name__ == "__main__":
    unittest.main()
