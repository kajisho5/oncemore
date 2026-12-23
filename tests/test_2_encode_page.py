"""The page of what encoding does in 2.0 (DECISIONS §501, §502), in a browser on the Rust engine."""

import json
import os
import re
import unittest
import unittest.mock

from .engine20 import ROOT, Case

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
                # and calls the disc's rate what it is there, an average
                told = pg.locator("#modal-body").inner_text()
                self.assertIn({"en-US": "Average video bitrate:", "ja-JP": "平均映像ビットレート:"}[lang], told)
                self.assertNotIn({"en-US": "Video bitrate up to", "ja-JP": "映像ビットレートの上限"}[lang], told)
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

    def test_what_the_engine_says_is_in_japanese(self):
        """Little free space, its kinds of file named, and the log's line of the rates."""
        d = self.long_disc(fit="disc")
        run = lambda free, **more: self.cli("build", d, "-o", os.path.join(d, "out"), "--format", "bluray", "--json", ONCEMORE_TEST_FREE_SPACE=str(free), **more)
        need = next(e["needed"] for e in map(json.loads, run(1000, ok=False).stdout.splitlines()) if e.get("problem") == "no_space")
        said = [e.get("message", "") for e in map(json.loads, run(int(need * 1.02)).stdout.splitlines())]
        little = next(x for x in said if x.startswith("little free space"))
        self.assertIn("the notes for a second pass", little)
        rates = next(x for x in said if "in the busiest scenes" in x)
        with open(os.path.join(ROOT, "rust", "src", "buildflow.rs"), encoding="utf-8") as f, open(os.path.join(ROOT, "rust", "src", "space.rs"), encoding="utf-8") as g:
            kinds = set(re.findall(r'"(the [a-z ]+)"\.(?:into|to_string)\(\)\)', f.read() + g.read()))
        self.assertGreaterEqual(kinds, {"the encoded titles", "the menus", "the disc folder", "the notes for a second pass", "the title being encoded"})
        with self.page(self.serve(d), lang="ja-JP") as pg:
            self.assertEqual(pg.evaluate("(k) => k.filter((x) => !SAID_SPACE[x])", sorted(kinds)), [])
            for x in (little, rates):
                ja = pg.evaluate("(x) => saidJa(x)", x)
                self.assertNotRegex(ja.split("（/")[0], r"\b(the|and|for|average|scenes)\b", ja)
            self.assertIn("映像は平均で最大", pg.evaluate("(x) => saidJa(x)", rates))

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
        words = {"en-US": ("This file can go on the disc without being encoded again", "Goes on the disc as it is, with nothing lost", "Is encoded: it is cut to fill the frame.", "As it is",
                           "Is encoded: a group of pictures is"),
                 "ja-JP": ("このファイルは、再エンコードせずに入れられます", "画質を変えずに、そのまま入ります", "エンコードします。理由：画面いっぱいに広げる設定があります。", "そのまま",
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

    def test_the_choice_and_the_list_can_be_read(self):
        """The select beside its button, and the words of the list's narrow column, at the usual and at the smallest window."""
        d = self.project(transcode="auto")
        for lang, size in ((lang, size) for lang in ("en-US", "ja-JP") for size in ((1400, 900), (960, 572))):
            with self.subTest(lang=lang, size=size), self.page(self.serve(d), lang=lang, size=size) as pg:
                pg.evaluate("S.leftTab='timelines';select('title','a')")
                pg.locator('[data-seen=encoding][data-id=a]').wait_for()
                wide = pg.evaluate("""() => { const s = document.querySelector('#ti-enc'), c = document.createElement('canvas').getContext('2d');
                    c.font = getComputedStyle(s).font;
                    return [s.clientWidth, Math.max(...[...s.options].map((o) => c.measureText(o.text).width))]; }""")
                self.assertGreater(wide[0], wide[1] + 20)     # (its longest answer, and the arrow)
                pg.wait_for_function("() => [...document.querySelectorAll('.nav-item[data-view=title] .c-len')].every((x) => x.textContent)")
                cells = pg.evaluate("[...document.querySelectorAll('.nav-item[data-view=title] .c-len')].map((x) => [x.innerText, x.scrollWidth <= x.clientWidth])")
                self.assertEqual([x for x in cells if not x[1]], [], cells)

    def test_the_list_says_what_will_be_not_what_is_set(self):
        """A file that breaks the rules is encoded, set to be used as it is or not: the list and Properties say the same."""
        d = self.project(transcode=False)
        p = self.read(d)
        p["titles"][1] = {"id": "b", "source": "long.mp4", "transcode": False}
        self.write(d, p)
        for lang, words in (("en-US", ["As it is", "At build", "At build"]), ("ja-JP", ["そのまま", "ビルド時", "ビルド時"])):
            with self.subTest(lang), self.page(self.serve(d), lang=lang) as pg:
                pg.evaluate("S.leftTab='timelines';select('title','b')")
                pg.wait_for_function("(w) => JSON.stringify([...document.querySelectorAll('.nav-item[data-view=title] .c-len')].map((x) => x.innerText)) === JSON.stringify(w)", arg=words)
                self.says(pg, {"en-US": "so it is encoded", "ja-JP": "エンコードします"}[lang])

    def test_the_chapters_of_a_picture_used_as_it_is(self):
        """They can start elsewhere: said under the choice and where they are set, and that leads to the choice."""
        d = self.project(transcode="auto", chapters=["0", "2.5"])
        for lang, said in (("en-US", "its chapters may start up to half a second from where they are set"), ("ja-JP", "設定した時刻から最大 0.5 秒ずれる")):
            with self.subTest(lang), self.page(self.serve(d), lang=lang) as pg:
                pg.evaluate("select('title','a')")
                self.says(pg, said)
                self.says(pg, said, "#ch-moves")
                pg.locator("#ch-moves [data-seen=encoding]").click()
                pg.wait_for_function("() => document.activeElement?.id === 'ti-enc'")
                pg.locator("#ti-enc").select_option("true")
                pg.wait_for_function("() => !document.querySelector('#ch-moves').textContent")
                pg.evaluate("undo()")
                self.says(pg, said, "#ch-moves")
                # without a chapter there is nothing to say
                pg.evaluate("commit((p) => { delete p.titles[0].chapters; })")
                pg.wait_for_function("() => !document.querySelector('#ch-moves').textContent && !document.querySelector('#ti-enc-said').textContent.includes('0.5 秒') && !document.querySelector('#ti-enc-said').textContent.includes('a second')")
                pg.evaluate("undo()")
                self.saved(pg)
                # the check says it in the page's language
                pg.evaluate("select('build')")
                pg.locator("#btn-check").click()
                pg.locator("#modal-body .issues").wait_for()
                self.assertTrue([x for x in pg.locator("#modal-body .issues li").all_inner_texts() if {"en-US": "up to half a second from where they are set", "ja-JP": said}[lang] in x])
                pg.keyboard.press("Escape")

    def test_the_build_does_not_call_it_an_encode(self):
        """The step of a title that goes on as it is, beside one that is encoded: as its Properties and the list said. The second build has both from the first."""
        d = self.project(transcode="auto")
        p = self.read(d)
        p["titles"] = p["titles"][:2]
        self.write(d, p)
        for lang, copied, encoded in (("en-US", "Copying title “a” as it is", "Encoding title “b”"), ("ja-JP", "タイトル「a」をそのままコピー", "タイトル「b」をエンコード")):
            with self.subTest(lang), self.page(self.serve(d), lang=lang) as pg:
                pg.evaluate("select('build')")
                pg.locator("input[name=kind][value=folder]").check()
                pg.locator("#start").click()
                pg.wait_for_function("() => S.job && S.job.done", timeout=180_000)
                self.assertTrue(pg.evaluate("S.job.ok"), pg.evaluate("S.jobEvents.filter((e) => e.event === 'error')"))
                steps = pg.locator(".steps li .label > span:first-child").all_inner_texts()
                self.assertEqual([x for x in steps if "“" in x or "「" in x], [encoded, copied])

    def test_what_does_not_fit_is_said_in_words_this_page_has(self):
        """Titles used as they are that are more than the disc: the way out is the choice, not the tick that 1.6 had."""
        d = self.project(transcode=False)
        for lang, way, tick in (("en-US", "to encode them", "Don't encode again"), ("ja-JP", "タイトルのプロパティで、エンコードするように", "「再エンコードしない」")):
            with self.subTest(lang), unittest.mock.patch.dict(os.environ, {"ONCEMORE_TEST_BD_CAPACITY": "1000000"}), \
                    self.page(self.serve(d), lang=lang) as pg:
                pg.evaluate("select('build')")
                pg.locator("#btn-check").click()
                pg.wait_for_function("() => /GB/.test(document.querySelector('#modal-body')?.innerText)")
                told = pg.locator("#modal-body").inner_text()
                self.assertIn(way, told)
                self.assertNotIn(tick, told + pg.evaluate("t('err_not_fit_copy')"))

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
