"""Picture subtitles (2.0, DECISIONS §497; rust/src/reopen/pictures.rs): a disc's own on another disc, on a DVD in the
colours it has, moved and taken out."""

import os
import subprocess
import unittest

from oncemore._vendor.bdmvkit import pgs

from .reopen20 import Discs


class Pictures(Discs):
    def imported(self, disc, *more, **settings):
        """(the folder of a project with the disc's titles, its data); `settings`: those of the disc to be made"""
        to = os.path.join(self.folder(), "new")
        if settings:
            os.makedirs(to)
            self.write(to, {"version": 1, "disc": {"label": "X", **settings}, "titles": [], "menus": []})
        self.events("import-disc", disc, to, *more)
        d = self.read(to)
        if settings:
            # (a project of nothing yet becomes one for the disc's kind: this one is to be another)
            d["disc"] = {"label": "X", **settings}
            for t in d["titles"]:
                t.pop("transcode", None)
            self.write(to, d)
        return to, d

    def build(self, folder):
        out = os.path.join(self.folder(), "NEW")
        said = self.events("build", folder, "-o", out, "--fast", "--no-cache", "--try")
        self.assertEqual(said[-1]["tried"]["faults"], 0, said[-1]["tried"])
        return out, said

    def rows(self, server, title, k=0):
        s = title["subtitles"][k]
        status, r = server.call("/api/reopen_pictures", "POST", {"track": s})
        self.assertEqual(status, 200, r)
        return r

    def sup(self, clip):
        """The compositions of a clip's picture subtitle, and when its film begins."""
        out = os.path.join(self.folder(), "a.sup")
        self.ffmpeg("-copyts", "-i", clip, "-map", "0:s:0", "-c", "copy", out)
        first = float(self.probe(clip, "-select_streams", "v:0")["streams"][0]["start_time"])
        with open(out, "rb") as f:
            return [(pts / 90000 - first, objs, pal) for pts, objs, pal in pgs.decode(f.read())]

    def test_a_blurays_pictures_on_a_bluray_that_is_encoded(self):
        """Encoded again at the same size: the very same pictures at the same times. One moved, one taken out: so it is."""
        to, d = self.imported(self.built("bluray"), "--title", "1")
        clip = os.path.join(to, d["titles"][0]["source"])
        before = self.sup(clip)
        self.assertEqual(sum(1 for x in before if x[1]), 2)
        d["titles"][0]["transcode"] = True
        self.write(to, d)
        out, _ = self.build(to)
        after = self.sup(os.path.join(out, "BDMV", "STREAM", "00001.m2ts"))
        self.assertEqual([x[1:] for x in after if x[1]], [x[1:] for x in before if x[1]])
        for a, b in zip(before, after):
            self.assertAlmostEqual(a[0], b[0], delta=0.05)
        d["titles"][0]["subtitles"][0]["pictures"] = [{"number": 1, "removed": True}, {"number": 2, "start": 1.5, "end": 5}]
        self.write(to, d)
        out, _ = self.build(to)
        moved = self.sup(os.path.join(out, "BDMV", "STREAM", "00001.m2ts"))
        shown = [x[0] for x in moved if x[1]]
        self.assertEqual(len(shown), 1)
        self.assertAlmostEqual(shown[0], 1.5, delta=0.05)
        self.assertAlmostEqual(next(x[0] for x in moved if x[0] > shown[0]), 5, delta=0.05)
        self.python_refuses(d, "titles[0].subtitles[0].stream", "titles[0].subtitles[0].pictures")

    def test_project_preview_of_imported_subtitles(self):
        """Use the actual DVD bitmaps, including a retimed cue, under the normal simulator controls."""
        to, d = self.imported(self.built("dvd"), "--title", "1")
        title = d["titles"][0]
        d["disc"]["first_play"] = "title:" + title["id"]
        track = title["subtitles"][0]
        track.update(default=True, pictures=[{"number": 1, "removed": True}, {"number": 2, "start": 1.25, "end": 2.75}])
        self.write(to, d)
        server = self.serve(to)
        data = self.rows(server, title)
        expected = data["pictures"][1]
        with self.page(server, lang="ja-JP") as page:
            page.evaluate("runCommand('preview')")
            page.locator("#sim-sub").wait_for()
            page.evaluate("() => { S.simPlay = false; return simCall('seek:1.5'); }")
            page.select_option("#sim-sub", "1")
            image = page.locator("#sim-screen .sub-now img")
            image.wait_for()
            page.wait_for_function("() => document.querySelector('#sim-screen .sub-now img')?.naturalWidth > 0")
            self.assertIn("00002.png", image.get_attribute("src"))
            self.assertAlmostEqual(image.evaluate("el => parseFloat(el.style.top)"), 100 * expected["y"] / data["frame"][1], places=3)
            self.assertIn("画像字幕", page.inner_text("#sim-caption-note"))
            page.select_option("#sim-sub", "0")
            self.assertEqual(image.count(), 0)
            self.assertEqual(page.inner_text("#sim-caption-note"), "")
            page.select_option("#sim-sub", "1")
            image.wait_for()
            page.evaluate("simCall('seek:3.5')")
            page.wait_for_function("() => !!document.querySelector('#sim-screen .sub-now')?.paint")
            self.assertEqual(image.count(), 0)

    def test_a_blurays_pictures_on_a_dvd_and_back(self):
        """On a DVD they are drawn at its size in few colours, at their times and places; that DVD's title is then taken
        off again with its colours, and made into a DVD once more without a change."""
        bluray, _ = self.imported(self.built("bluray"), "--title", "1")
        first = self.rows(self.serve(bluray), self.read(bluray)["titles"][0])
        self.assertEqual(first["frame"], [1280, 720])
        to, d = self.imported(self.built("bluray"), "--title", "1", standard="NTSC", aspect="16:9")
        out, _ = self.build(to)
        seen = []
        for again in range(2):
            to, d = self.imported(out)
            t = d["titles"][0]
            self.assertEqual((len(t["subtitles"]), t["subtitles"][0]["lang"], len(t["subtitles"][0]["palette"])), (1, "ja", 16))
            server = self.serve(to)
            r = self.rows(server, t)
            self.assertEqual((r["frame"], len(r["pictures"])), ([720, 480], 2))
            for a, b in zip(first["pictures"], r["pictures"]):
                self.assertAlmostEqual(a["start"], b["start"], delta=0.1)
                self.assertAlmostEqual(a["end"], b["end"], delta=0.1)
                self.assertAlmostEqual(a["x"] * 720 / 1280, b["x"], delta=3)
                self.assertAlmostEqual(a["y"] * 480 / 720, b["y"], delta=3)
                self.assertAlmostEqual(a["w"] * 720 / 1280, b["w"], delta=6)
            status, png = server.call("/api/reopen_picture?key=" + r["pictures"][0]["image"])
            self.assertEqual(status, 200)
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-f", "rawvideo", "-pix_fmt", "rgba", "-"], input=png, capture_output=True, check=True).stdout
            colours = {raw[i:i + 3] for i in range(0, len(raw), 4) if raw[i + 3]}
            self.assertLessEqual(len(colours), 3)
            self.assertGreater(max(min(c) for c in colours), 200)       # (its white is white)
            seen.append(raw)
            self.assertEqual(server.call("/api/reopen_picture?key=../" + "a" * 21 + "/1.png")[0], 404)
            out, said = self.build(to)
            self.assertEqual([e for e in said if e.get("level") == "warn"], [])
        self.assertEqual(seen[0], seen[1])

    def test_what_is_not_there_is_said(self):
        to, d = self.imported(self.built("bluray"), "--title", "1", standard="NTSC", aspect="16:9")
        d["titles"][0]["subtitles"][0]["stream"] = 4
        self.write(to, d)
        r = self.cli("validate", to, ok=False)
        self.assertIn("has no picture subtitle 4", r.stdout + r.stderr)
        del d["titles"][0]["subtitles"][0]["stream"]
        d["titles"][0]["subtitles"][0]["pictures"] = [{"number": 1, "removed": True}]
        self.write(to, d)
        self.assertIn("pictures is for a picture subtitle", (lambda r: r.stdout + r.stderr)(self.cli("validate", to, ok=False)))

    def test_two_ask_at_once(self):
        """The page's rows and its lane ask for the same track at the same time: both get it."""
        from concurrent.futures import ThreadPoolExecutor
        to, d = self.imported(self.built("dvd"), "--title", "1")
        server = self.serve(to)
        track = d["titles"][0]["subtitles"][0]
        with ThreadPoolExecutor(6) as pool:
            got = list(pool.map(lambda _: server.call("/api/reopen_pictures", "POST", {"track": track}), range(6)))
        self.assertEqual([(s, len(r.get("pictures", []))) for s, r in got], [(200, 2)] * 6, got)

    def test_the_rows_on_the_page(self):
        """The rows show the pictures; one is moved and one taken out and put back, each one step of Undo."""
        to, d = self.imported(self.built("dvd"), "--title", "1")
        server = self.serve(to)
        tid = d["titles"][0]["id"]
        with self.page(server, lang="ja-JP") as page:
            page.evaluate("(id) => select('title', id)", tid)
            page.locator(".ro-pictures tr").first.wait_for()
            self.assertEqual(page.locator(".ro-pictures tr").count(), 2)
            page.locator(".ro-pictures tr").last.scroll_into_view_if_needed()
            page.wait_for_function("() => [...document.querySelectorAll('.ro-pictures img')].every((x) => x.complete && x.naturalWidth > 20)")
            self.assertIn("ディスクの画像字幕 1", page.locator("[data-sub='0']").first.inner_text())
            page.click(".ro-pictures tr[data-picture='0'] [data-gone]")
            page.locator(".ro-pictures tr[data-picture='0'].ro-gone").wait_for()
            page.fill(".ro-pictures tr[data-picture='1'] [data-f=start]", "00:00:03.500")
            page.press(".ro-pictures tr[data-picture='1'] [data-f=start]", "Tab")
            page.wait_for_function("(id) => S.project.titles.find((x) => x.id === id).subtitles[0].pictures.length === 2", arg=tid)
            self.saved(page)
            got = self.read(to)["titles"][0]["subtitles"][0]["pictures"]
            self.assertEqual((got[0], got[1]["number"], got[1]["start"]), ({"number": 1, "removed": True}, 2, "00:00:03.500"))
            page.evaluate("undo()")
            page.evaluate("undo()")
            self.assertNotIn("pictures", page.evaluate("(id) => S.project.titles.find((x) => x.id === id).subtitles[0]", tid))


if __name__ == "__main__":
    unittest.main()
