"""The page of what encoding does in 2.0 (DECISIONS §501, §502), in a browser on the Rust engine."""

import os
import unittest
import unittest.mock

from .engine20 import Case

DISC = {"version": 1, "disc": {"label": "P", "standard": "NTSC", "aspect": "16:9", "format": "bluray"}, "menus": []}


class WholeDiscPage(Case):
    """disc.bluray.fit: the switch, the line in the Build panel, a new project."""

    def long_disc(self, **bluray):
        """Four seconds on a disc of 6 MB: about 10 Mbit/s all through."""
        env = unittest.mock.patch.dict(os.environ, {"ONCEMORE_TEST_BD_CAPACITY": "6000000"})
        env.start()
        self.addCleanup(env.stop)
        d = self.folder()
        self.video(os.path.join(d, "a.mp4"), seconds=4, size="1280x720", rate=30)
        self.write(d, dict(DISC, disc=dict(DISC["disc"], bluray={"video": "720", "end_black": 0, **bluray}), titles=[{"id": "a", "source": "a.mp4"}]))
        return d

    def test_an_old_long_project_is_offered_the_whole_disc(self):
        d = self.long_disc()
        for lang, offer, use, said in (
                ("en-US", "This disc has room for a better picture.", "Use the whole disc", "The busiest scenes get up to 40 Mbit/s."),
                ("ja-JP", "このディスクには、もっと高画質で入れる余裕があります。", "ディスクをいっぱいまで使う", "動きの激しい場面には最大 40 Mbit/s を使います。")):
            with self.subTest(lang), self.page(self.serve(d), lang=lang) as pg:
                pg.evaluate("select('build')")
                line = pg.locator("#fit-line")
                line.wait_for()
                self.assertIn(offer, line.inner_text())
                pg.get_by_role("button", name=use, exact=True).click()
                self.assertIn(said, line.inner_text())
                self.saved(pg)
                self.assertEqual(self.read(d)["disc"]["bluray"], {"video": "720", "end_black": 0, "fit": "disc"})
                # a fast build is one pass, and says so
                pg.locator("#fast").check()
                self.assertNotIn(said, line.inner_text())
                pg.locator("#fast").uncheck()
                # the check draws the most a scene may use
                pg.locator("#btn-check").click()
                pg.locator("#rate-timeline .rt-peak").wait_for(state="attached")
                pg.keyboard.press("Escape")
                # one Undo takes it back
                pg.evaluate("undo()")
                self.saved(pg)
                self.assertNotIn("fit", self.read(d)["disc"]["bluray"])

    def test_the_switch(self):
        d = self.long_disc()
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('disc')")
            pg.locator("#bd-fit").check()
            self.saved(pg)
            self.assertEqual(self.read(d)["disc"]["bluray"]["fit"], "disc")
            pg.locator("#bd-fit").uncheck()
            self.saved(pg)
            self.assertNotIn("fit", self.read(d)["disc"]["bluray"])
            # not there for a DVD, nor on the engine that cannot
            pg.evaluate("S.engine = 'python'; renderAll()")
            self.assertEqual(pg.locator("#bd-fit").count(), 0)

    def test_a_short_disc_says_nothing(self):
        d = self.long_disc()
        with unittest.mock.patch.dict(os.environ, {"ONCEMORE_TEST_BD_CAPACITY": "25000000000"}), self.page(self.serve(d)) as pg:
            pg.evaluate("select('build')")
            pg.wait_for_function("() => S.encPlan")
            self.assertEqual(pg.locator("#fit-box").inner_text(), "")

    def test_new_projects(self):
        for fmt, want in (("bluray", {"fit": "disc"}), ("dvd", None)):
            with self.subTest(fmt), self.page(self.serve(self.folder())) as pg:
                pg.locator("#np-label").wait_for()
                pg.locator(f"input[name=np-mode][value={fmt}]").check()
                pg.locator("#np-empty").click()
                pg.wait_for_function("() => P()")
                self.assertEqual(pg.evaluate("P().disc.bluray ?? null"), want)
        # the sample too; asked without the word, as 1.6 asks, nothing is written
        for body, want in (({"sample": True, "bluray_fit": "disc"}, "disc"), ({}, None)):
            with self.subTest(body):
                d = self.folder()
                self.assertEqual(self.serve(d).call("/api/new", "POST", {"format": "bluray", **body})[0], 200)
                self.assertEqual(self.read(d)["disc"].get("bluray", {}).get("fit"), want)

    def test_the_second_pass_is_shown(self):
        d = self.long_disc(fit="disc")
        # (noise: more than the disc holds)
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=8", "-vf", "noise=alls=70:allf=t",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p", os.path.join(d, "a.mp4"))
        with unittest.mock.patch.dict(os.environ, {"ONCEMORE_TEST_BD_CAPACITY": "16000000"}), self.page(self.serve(d), lang="ja-JP") as pg:
            pg.evaluate("select('build')")
            pg.locator("input[name=kind][value=folder]").check()
            pg.locator("#start").click()
            pg.wait_for_function("() => S.job && S.job.done", timeout=180_000)
            self.assertTrue(pg.evaluate("S.job.ok"), pg.evaluate("S.jobEvents.filter((e) => e.event === 'error')"))
            steps = pg.locator(".steps li .label").all_inner_texts()
            said = "\n".join(steps)
            self.assertIn("「a」の 2 回目のエンコード", said)
            self.assertRegex(said, r"2 回目：0\.\d+ GB を 0\.01[56] GB に収めます")
            self.assertNotIn("Second pass", said)


class AsItIsPage(Case):
    """A title's `transcode`: the choice, what it leads to, the list of titles, a new title."""

    def project(self, **more):
        d = self.folder()
        good = ("-c:v", "libx264", "-preset", "ultrafast", "-profile:v", "high", "-level", "4.1", "-bf", "2", "-keyint_min", "24", "-sc_threshold", "0", "-pix_fmt", "yuv420p", "-c:a", "aac")
        for name, gop in (("good.mp4", 24), ("long.mp4", 240)):
            self.ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=24000/1001:duration=4", "-f", "lavfi", "-i", "sine=duration=4", *good, "-g", str(gop),
                        "-shortest", os.path.join(d, name))
        self.write(d, {"version": 1, "disc": {"label": "P", "standard": "NTSC", "aspect": "16:9", "format": "bluray", "bluray": {"video": "720"}}, "menus": [],
                       "titles": [{"id": "a", "source": "good.mp4", **more}, {"id": "b", "source": "long.mp4", "scan": "progressive"}, {"id": "c", "source": "good.mp4"}]})
        return d

    @staticmethod
    def says(pg, text, at="#ti-enc-said"):
        pg.wait_for_function("([at, x]) => document.querySelector(at)?.textContent.includes(x)", arg=[at, text])

    def test_the_choice_and_what_it_leads_to(self):
        d = self.project()
        words = {"en-US": ("This file can go on the disc without being encoded again", "Goes on the disc as it is, with nothing lost", "Is encoded: it is cut to fill the frame.", "Goes on as it is",
                           "Is encoded: a group of pictures is"),
                 "ja-JP": ("このファイルは、再エンコードせずに入れられます", "画質を変えずに、そのまま入ります", "エンコードします。理由：画面いっぱいに広げる設定があります。", "そのまま入ります",
                           "エンコードします。理由：キーフレームの間隔が")}
        before = self.read(d)
        for lang, (can, goes, fill, listed, long) in words.items():
            self.write(d, before)
            with self.subTest(lang), self.page(self.serve(d), lang=lang) as pg:
                pg.evaluate("select('title', 'a')")
                self.says(pg, can)
                pg.locator("#ti-enc").select_option("auto")
                self.says(pg, goes)
                pg.locator("#ti-fit").select_option("fill")
                self.says(pg, fill)
                pg.locator("#ti-fit").select_option("__none__")
                self.says(pg, goes)
                # the list says it too, and leads to the choice
                pg.evaluate("S.leftTab='timelines';select('title','b')")
                pg.locator('[data-seen=encoding][data-id=a]').wait_for()
                self.assertEqual(pg.locator('[data-seen=encoding]').all_inner_texts(), [listed])
                pg.locator('[data-seen=encoding]').click()
                pg.wait_for_function("() => S.sel.id === 'a' && document.activeElement?.id === 'ti-enc'")
                pg.evaluate("select('title', 'b')")
                pg.locator("#ti-enc").select_option("auto")
                self.saved(pg)
                self.assertEqual([x.get("transcode") for x in self.read(d)["titles"]], ["auto", "auto", None])
                self.assertEqual(self.read(d)["titles"][1]["scan"], "progressive")   # (automatic takes nothing away)
                pg.locator("#ti-enc").select_option("false")
                self.says(pg, long.split("：")[-1].split(": ")[-1])
                self.saved(pg)
                self.assertEqual({k: v for k, v in self.read(d)["titles"][1].items() if k in ("transcode", "scan")}, {"transcode": False})
                # each choice is one step back
                pg.evaluate("undo()")
                self.saved(pg)
                self.assertEqual({k: v for k, v in self.read(d)["titles"][1].items() if k in ("transcode", "scan")}, {"transcode": "auto", "scan": "progressive"})

    def test_several_titles_in_one_step(self):
        d = self.project(transcode="auto")
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('title', 'a')")
            pg.locator("#ti-enc-others").click()
            pg.locator("[data-other=c]").uncheck()
            pg.locator("#enc-use").click()
            self.saved(pg)
            self.assertEqual([x.get("transcode") for x in self.read(d)["titles"]], ["auto", "auto", None])
            pg.evaluate("undo()")
            self.saved(pg)
            self.assertEqual([x.get("transcode") for x in self.read(d)["titles"]], ["auto", None, None])

    def test_a_new_title_is_left_to_it(self):
        d = self.project()
        with self.page(self.serve(d)) as pg:
            pg.evaluate("mediaAction('title', 'good.mp4')")
            self.saved(pg)
            self.assertEqual(self.read(d)["titles"][-1]["transcode"], "auto")
            # the engine that cannot: as before, with its tick
            pg.evaluate("S.engine = 'python'; renderAll(); mediaAction('title', 'good.mp4')")
            self.assertEqual(pg.evaluate("P().titles.at(-1).transcode ?? null"), None)
            self.assertEqual((pg.locator("#ti-enc").count(), pg.locator("#ti-copy").count()), (0, 1))


if __name__ == "__main__":
    unittest.main()
