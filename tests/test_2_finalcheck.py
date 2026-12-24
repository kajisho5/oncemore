"""The final check: what only a person can judge, one thing after another (DECISIONS §549;
rust/src/gui/finalcheck.rs, oncemore/gui/static/app.js, "the final check")."""

import json
import os
import re
import shutil
import time
import unittest

from oncemore.project import frame_at

from .engine20 import Case

KEPT = "oncemore.check.json"


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Recital(Case):
    """A disc of two videos: one a browser plays as it is, one of which a part has to be made."""

    def recital(self, **disc):
        d = self.folder()
        self.video(os.path.join(d, "media", "one.mp4"), seconds=24)
        # (black and silent from 8 to 11 s, one picture from 13 to 17 s)
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=20", "-f", "lavfi", "-i", "sine=440:d=24", "-filter_complex",
                    "[0:v]loop=100:1:325,drawbox=c=black:t=fill:enable='between(t,8,10.99)'[v];[1:a]volume=0:enable='between(t,8,11)'[a]", "-map", "[v]", "-map", "[a]",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "25", "-c:a", "ac3", os.path.join(d, "media", "two.mts"))
        self.write(d, {"version": 1, "disc": {"label": "RECITAL", "standard": "PAL", "aspect": "16:9", "first_play": "menu:top", **disc},
                       "titles": [{"id": "t1", "name": "Part one", "source": "media/one.mp4", "chapters": [{"time": 0, "name": "Overture"}, {"time": 10, "name": "Saito Hana"}], "auto_chapter_menu": True},
                                  {"id": "t2", "name": "Part two", "source": "media/two.mts", "chapters": [{"time": 0, "name": "A"}, {"time": 12, "name": "B"}]}],
                       "menus": [{"id": "top", "texts": [{"text": "Recital", "x": 60, "y": 60, "size": 40}],
                                  "buttons": [{"id": "b1", "label": "Part one", "x": 100, "y": 300, "size": 24, "action": "title:t1"},
                                              {"id": "b2", "label": "Chapters", "x": 100, "y": 380, "size": 24, "action": "menu:chapters_t1"}]}]})
        return d


class Server(Recital):
    def test_the_places_worth_a_look(self):
        server = self.serve(self.recital())
        ask = lambda **k: server.call("/api/spots", "POST", {"path": "media/two.mts", "start": 0, "end": 24, **k})
        code, r = ask()[:2]
        self.assertEqual(code, 200, r)
        found = {x["kind"]: (x["start"], x["end"]) for x in r["spots"] if x["kind"] != "still" or x["start"] > 12}
        for kind, a, b in (("black", 8, 11), ("silent", 8, 11), ("still", 13, 17)):
            self.assertAlmostEqual(found[kind][0], a, delta=0.2, msg=kind)
            self.assertAlmostEqual(found[kind][1], b, delta=0.2, msg=kind)
        # a part of it, in the recording's own times; one that goes on at the part's end ends there
        r = ask(start=6, end=10)[1]
        self.assertEqual([x["kind"] for x in r["spots"] if x["kind"] == "black"], ["black"])
        black = next(x for x in r["spots"] if x["kind"] == "black")
        self.assertAlmostEqual(black["start"], 8, delta=0.2)
        self.assertAlmostEqual(black["end"], 10, delta=0.2)
        self.assertEqual(ask(start=1, end=6)[1], {"spots": []})
        for wrong in ({"start": 5, "end": 5}, {"start": -1, "end": 5}, {"start": 0, "end": 901}, {"start": "0", "end": 5}):
            self.assertEqual(ask(**wrong)[0], 400, wrong)
        self.assertEqual(ask(path="media/none.mpg")[0], 404)

    def test_what_was_said_is_kept_beside_the_project(self):
        d = self.recital()
        server = self.serve(d)
        self.assertEqual(server.call("/api/final_check")[1], {})
        before = open(os.path.join(d, "project.oncemore.json"), encoding="utf-8").read()
        said = {"marks": {"head:t1:10000": {"on": "a1", "is": "fix", "note": "一拍早い"}, "links:top": {"on": "b2", "is": "ok"}},
                "names": ["斉藤 花"], "from": "名簿.xlsx", "spots": {"media/one.mp4|9|0.00|24.00": [["black", 1, 2.5]]}}
        self.assertEqual(server.call("/api/final_check", "POST", said)[0], 200)
        self.assertEqual(server.call("/api/final_check")[1], {"version": 1, **said})
        self.assertEqual(open(os.path.join(d, "project.oncemore.json"), encoding="utf-8").read(), before)
        for wrong in ({}, {"marks": []}, {"marks": {"a": {"is": "ok"}}}, {"marks": {"a": {"on": "x", "is": "yes"}}},
                      {"marks": {}, "names": [1]}, {"marks": {}, "spots": {"a": [["black", 1]]}}):
            self.assertEqual(server.call("/api/final_check", "POST", wrong)[0], 400, wrong)
        self.assertEqual(server.call("/api/final_check")[1], {"version": 1, **said})
        # a project saved under another name has been looked at as much
        there = os.path.join(self.folder(), "copy")
        code, r = server.call("/api/save_as", "POST", {"path": there})[:2]
        self.assertEqual(code, 200, r)
        self.assertEqual(json.load(open(os.path.join(there, KEPT), encoding="utf-8")), {"version": 1, **said})
        # a file somebody spoiled: nothing was looked at
        with open(os.path.join(server.call("/api/state")[1]["dir"], KEPT), "w", encoding="utf-8") as f:
            f.write("[1")
        self.assertEqual(server.call("/api/final_check")[1], {})

    def made(self, server, query):
        for _ in range(600):
            code, r = server.call("/api/proxy?" + query, "POST")[:2]
            if code != 200 or r["state"] in ("ready", "error"):
                return code, r
            time.sleep(0.05)
        self.fail("the copy was not made")

    def test_a_part_is_made_where_all_would_take_long(self):
        d = self.recital()
        server = self.serve(d)
        part = "path=media/two.mts&format=webm&from=10.000&to=15.000"
        code, r = self.made(server, part)
        self.assertEqual((code, r["state"], r.get("whole")), (200, "ready", None), r)
        out = os.path.join(self.folder(), "part.webm")
        with open(out, "wb") as f:
            f.write(server.call("/api/proxy?" + part)[1])
        self.assertAlmostEqual(float(self.probe(out)["format"]["duration"]), 5, delta=0.2)
        # (all of it was not made on the way)
        self.assertNotEqual(server.call("/api/proxy?path=media/two.mts&format=webm")[0], 200)
        # one that plays as it is needs no part
        self.assertEqual(self.made(server, "path=media/one.mp4&format=mp4&from=3&to=8")[1].get("whole"), True)
        for wrong in ("from=5&to=5", "from=-1&to=3", "from=0&to=121", "to=0"):
            self.assertEqual(self.made(server, "path=media/two.mts&format=webm&" + wrong)[0], 400, wrong)

    def test_the_sheet_is_a_file_of_the_project(self):
        d = self.recital()
        server = self.serve(d)
        code, r = server.call("/api/export", "POST", {"kind": "check_sheet", "name": "チェック表", "html": "<!doctype html><p>表</p>"})[:2]
        self.assertEqual(code, 200, r)
        self.assertEqual(r["path"], "exports/チェック表.html")
        self.assertEqual(open(os.path.join(d, r["path"]), encoding="utf-8").read(), "<!doctype html><p>表</p>")
        self.assertEqual(server.call("/api/export", "POST", {"kind": "check_sheet", "name": "x"})[0], 400)


class Page(Recital):
    def opened(self, page):
        """The check, from the Build panel."""
        page.wait_for_function("() => S.project && document.querySelector('#p-right')")
        page.evaluate("() => runCommand('ws_build')")
        page.click("#btn-final")
        self.at(page)

    def at(self, page, item=None):
        page.wait_for_function("(x) => document.querySelector('.fc-list [aria-selected=true]') && (!x || S.fc.at === x)", arg=item, timeout=60000)

    def kept(self, d, there):
        """What is kept beside the project, once `there` says that it has come."""
        for _ in range(200):
            try:
                with open(os.path.join(d, KEPT), encoding="utf-8") as f:
                    r = json.load(f)
                if there(r):
                    return r
            except (OSError, ValueError):
                pass
            time.sleep(0.05)
        self.fail("it was not kept")

    def tab(self, page, group, item=None):
        page.click(f".fc-tabs [data-g={group}]")
        self.at(page, item)

    def test_from_the_first_to_the_last(self):
        d = self.recital()
        with self.page(self.serve(d)) as page:
            self.opened(page)
            ids = page.evaluate("fcItems().filter((x) => !x.idle).map((x) => x.id)")
            self.assertEqual(ids, ["words:disc", "words:top", "words:chapters_t1", "head:t1:10000", "head:t2:12000", "start:t1", "end:t1", "start:t2", "end:t2",
                                   "links:disc", "links:top", "links:chapters_t1", "scan"])
            for x in ids[:-1]:
                self.at(page, x)
                if x == "end:t1":
                    page.fill("#fc-note", "the applause is cut")
                page.keyboard.press("Enter" if x != "links:top" else "x")
            # the videos are read; what is found comes after what was there
            self.at(page, "scan")
            page.click("#fc-scan")
            page.wait_for_function("() => document.querySelector('#fc-scan')?.hidden", timeout=90000)
            spots = page.evaluate("fcItems().filter((x) => x.kind === 'spot').map((x) => [x.ti, x.spot.kinds.join('+'), Math.round(x.time)])")
            # (black is silent too here: one place, and it is not said that it stands still)
            self.assertEqual([[x[0], sorted(x[1].split("+")), x[2]] for x in spots], [["t2", ["black", "silent"], 8], ["t2", ["still"], 13]])
            page.keyboard.press("ArrowDown")
            page.keyboard.press("Enter")
            page.keyboard.press("Enter")
            self.assertEqual(page.evaluate("S.fc.at"), "done")
            self.assertEqual(page.inner_text("#fc-count"), "0 left, 13 right, 2 to fix")
            self.assertIn("the applause is cut", page.inner_text(".fc-done"))
            page.keyboard.press("Escape")
            page.wait_for_function("() => document.querySelector('#modal').hidden")
            self.assertEqual(page.inner_text("#build-final .hint"), page.evaluate("t('fc_line')"))
            kept = self.kept(d, lambda r: len(r["marks"]) == 14)
        self.assertEqual(kept["marks"]["end:t1"]["note"], "the applause is cut")
        self.assertEqual({k for k, v in kept["marks"].items() if v["is"] == "fix"}, {"end:t1", "links:top"})

    def test_a_chapter_is_moved_by_its_pictures(self):
        # which picture the disc begins a chapter with is the engine's rule, and a time the page writes is that picture's
        d = self.recital()
        with self.page(self.serve(d)) as page:
            self.opened(page)
            times = [0, 0.04, 0.041, 9.99, 10, 40.006, 40.007, 1234.5678, 7199.999]
            for num, den in ((25, 1), (30000, 1001), (24000, 1001)):
                self.assertEqual(page.evaluate("([l, f]) => l.map((t) => fcPicture(t, f))", [times, num / den]), [frame_at(t, (num, den)) for t in times], num)
                back = page.evaluate("(f) => Array.from({ length: 4000 }, (_, i) => fcTime(i * 47, f))", num / den)
                self.assertEqual([frame_at(t, (num, den)) for t in back], [i * 47 for i in range(4000)], num)
            self.tab(page, "heads", "head:t1:10000")
            page.wait_for_function("() => document.querySelector('.fc-now video')?.readyState >= 2")
            # the five pictures round it are the recording's 248 to 252, the middle one what the chapter begins with
            asked = page.locator(".fc-frames img").evaluate_all("(l) => l.map((x) => Number(new URL(x.src).searchParams.get('t')))")
            self.assertEqual([frame_at(t, (25, 1)) for t in asked], [248, 249, 250, 251, 252])
            page.keyboard.press(".")
            self.at(page, "head:t1:10040")
            page.keyboard.press("Shift+Comma")
            self.at(page, "head:t1:9640")
            page.click(".fc-frames button:last-child")
            self.at(page, "head:t1:9720")
            # it never passes the chapter beside it, and goes back to where it was
            page.click("#fc-unmove")
            self.at(page, "head:t1:10000")
            self.saved(page)
            # said to be right, then moved: it is asked again
            page.keyboard.press("Enter")
            self.at(page, "head:t2:12000")
            page.evaluate("() => { moveChapter('t1', 1, 10.2); }")
            self.assertEqual(page.evaluate("fcItems().filter((x) => x.ti === 't1' && x.kind === 'head').map((x) => fcState(x))"), [""])

    def test_what_is_changed_is_asked_again(self):
        d = self.recital()
        with self.page(self.serve(d)) as page:
            self.opened(page)
            page.evaluate("() => { for (const x of fcItems()) if (!x.idle) S.fc.marks[x.id] = { on: x.on, is: 'ok' }; }")
            again = "() => fcItems().filter((x) => fcState(x) === 'again').map((x) => x.id)"
            self.assertEqual(page.evaluate(again), [])
            for change, ids in (("p.titles[0].chapters[1].name = 'Saito Hanako'", ["words:chapters_t1", "links:chapters_t1"]),
                                ("p.menus[0].buttons[1].action = 'title:t2'", ["words:top", "links:top"]),
                                ("p.titles[1].end_action = 'stop'", ["end:t2", "links:disc"]),
                                ("p.titles[1].out = 20", ["start:t2", "end:t2"])):
                page.evaluate(f"() => commit((p) => {{ {change}; }})")
                self.assertEqual(page.evaluate(again), ids, change)
                page.evaluate("() => undo()")
                self.assertEqual(page.evaluate(again), [], change)

    def test_the_names_of_the_programme(self):
        d = self.recital()
        with self.page(self.serve(d), lang="ja-JP") as page:
            self.opened(page)
            page.evaluate("() => commit((p) => { p.titles[0].chapters[1].name = '飯田 斎'; p.titles[1].chapters[1].name = 'ダンス'; })")
            page.click(".fc-item[data-id='words:list']")
            self.assertTrue(page.is_hidden("#fc-ok"))
            # (a different letter, one that is nowhere, one written wide, one with its mark apart)
            page.fill("#fc-names", "飯田 斉\n山田 太郎\nＲｅｃｉｔａｌ\nタ\u3099ンス")
            page.wait_for_function("() => document.querySelector('#fc-compared .fc-missing')")
            self.assertEqual(page.locator("#fc-compared mark").all_inner_texts(), ["斉", "斎"])
            self.assertEqual(page.locator("#fc-compared .fc-missing").text_content().strip(), "山田 太郎")
            self.assertTrue(page.is_visible("#fc-ok"))
            # on the menu's own page the letter is marked too, with what the list has
            page.click("#fc-compared [data-to]")
            self.at(page, "words:chapters_t1")
            self.assertEqual(page.locator(".fc-words mark").all_inner_texts(), ["斎"])
            self.assertIn("飯田 斉", page.inner_text(".fc-words"))
            # an old form of a character is another letter
            self.assertEqual(page.evaluate("fcCompare(['\\ufa19谷さん'], [{ text: '神谷さん' }])[0].is"), "near")
            page.keyboard.press("Escape")
            self.assertEqual(self.kept(d, lambda r: r["names"])["names"][0], "飯田 斉")

    def test_where_the_buttons_lead(self):
        d = self.recital()
        with self.page(self.serve(d)) as page:
            self.opened(page)
            self.tab(page, "links", "links:disc")
            page.wait_for_function("() => document.querySelectorAll('.fc-goal').length === 5")
            page.keyboard.press("ArrowDown")
            self.at(page, "links:top")
            page.wait_for_function("() => { const l = [...document.querySelectorAll('.fc-goal img')]; return l.length === 2 && l.every((i) => i.complete && i.naturalWidth); }")
            self.assertEqual(page.locator(".fc-goal").evaluate_all("(l) => l.map((x) => [x.firstElementChild.textContent, x.querySelector('.fc-to > span').textContent])"),
                             [["Part one", "Title: Part one"], ["Chapters", "Menu: Chapters (Part one)"]])
            # the button that is meant is lit on the menu, as the disc lights it
            page.locator(".fc-goal").nth(1).hover()
            page.wait_for_function("() => !document.querySelector('.fc-lit').hidden && document.querySelector('.fc-lit').src.startsWith('data:image/png')")
            self.assertEqual(page.locator(".fc-hot.on").get_attribute("data-b"), "1")
            # to the place itself, and back to the same thing
            page.click("#fc-place")
            page.wait_for_function("() => document.querySelector('#modal').hidden && S.sel.view === 'menu' && S.sel.id === 'top'")
            page.click("#fc-back .primary")
            self.at(page, "links:top")
            self.assertEqual(page.locator("#fc-back").count(), 0)

    def test_what_is_marked_is_kept_when_all_comes_late(self):
        """The Build panel and the check ask for what was marked before at the same time; the first answer comes last."""
        d = self.recital()
        with self.page(self.serve(d)) as page:
            page.wait_for_function("() => S.project && document.querySelector('#p-right')")
            page.evaluate("""() => { const real = window.api; let n = 0; window.__came = 0;
                window.api = async (path, opts) => { const mine = path === "/api/final_check" && !opts && ++n, r = await real(path, opts);
                    if (mine === 1) await new Promise((ok) => setTimeout(ok, 1500));
                    if (mine) window.__came++;
                    return r; };
                S.fc = null; runCommand("ws_build"); finalCheckBox(); }""")
            self.at(page, "words:disc")
            page.wait_for_function("() => window.__came === 1 || window.__came === 2 && !fcAsked")
            page.wait_for_timeout(1600)
            page.keyboard.press("Enter")
            self.assertEqual(self.kept(d, lambda r: r["marks"])["marks"]["words:disc"]["is"], "ok")

    def test_what_is_shown_leads_to_where_it_is_changed(self):
        """A name or a goal the check shows is pressed to go to its own field, and the check is come back to (§470)."""
        d = self.recital()
        with self.page(self.serve(d)) as page:
            self.opened(page)
            for item, press, field in (("words:disc", ".fc-words tr:nth-child(1) .fc-way", "label"), ("words:disc", ".fc-words tr:nth-child(3) .fc-way", "name"),
                                       ("links:disc", ".fc-goal[data-go='disc:first_play']", "first_play"), ("links:disc", ".fc-goal[data-go='end:t2']", "end_action"),
                                       ("links:disc", ".fc-goal[data-go='menu_key:t1']", "remote_menu")):
                page.evaluate("(x) => finalCheckBox(x)", item)
                self.at(page, item)
                page.click(press)
                page.wait_for_function("(k) => document.querySelector('#modal').hidden && document.activeElement?.dataset.k === k", arg=field)
                page.click("#fc-back .primary")
                self.at(page, item)
            self.assertEqual(page.evaluate("S.lastTitle"), "t1")
            # the name over the picture: its place in the timeline; a video's name in the list: its first entry below
            self.tab(page, "heads", "head:t1:10000")
            page.locator(".fc-of").nth(1).click()
            self.at(page, "head:t2:12000")
            page.click(".fc-head h3 .fc-way")
            page.wait_for_function("() => document.querySelector('#modal').hidden && S.sel.id === 't2' && S.playhead.t2 === 12")

    def test_the_sheet(self):
        d = self.recital()
        with self.page(self.serve(d)) as page:
            self.opened(page)
            page.click("#fc-sheet")
            page.wait_for_selector("#fc-made button", timeout=60000)
            html = open(os.path.join(d, page.inner_text("#fc-made button")), encoding="utf-8").read()
        rows = [[re.sub("<.*?>", "", c) for c in re.findall(r"<td.*?>(.*?)</td>", r)] for r in re.findall(r"<tr>(.*?)</tr>", html)]
        rows = [r[1:3] for r in rows if r]
        for want in (["When the disc is put in", "Menu: top"], ["Part one", "Title: Part one"], ["Saito Hana", "Part one › Chapter 2 “Saito Hana”"], ["Chapter 2 00:00:12", "B"],
                     ["Watch to the end", "Menu: top"]):
            self.assertIn(want, rows)
        self.assertEqual(html.count('<img src="data:image/png'), 2)
        self.assertNotRegex(html, r"https?://")
