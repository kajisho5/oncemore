"""The page says how the disc was tried: the build's card, the report, the burn that stops, File > Try a disc
(2.0, check; oncemore/gui/static/app.js, "2.0: check"; DECISIONS §496)."""

import os
import re
import shutil
import unittest

from . import check_kinds
from .press_all import TRIED
from .test_2_check_jobs import App


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Page(App):
    def built(self):
        """The app with the project's image made and tried; its path."""
        self.app()
        ok, r, _ = self.job("build", {"kind": "iso", "fast": True})
        self.assertTrue(ok, r)
        return r["iso"]

    def ready(self, page):
        page.wait_for_function("() => S.project && document.querySelector('#p-right')")

    def to_build(self, page):
        self.ready(page)
        page.evaluate("() => select('build')")
        page.wait_for_selector("#start")

    def burn_dialog(self, page, iso):
        page.evaluate("S.recorder = '/dev/sr0'")
        page.evaluate("(p) => api('/api/disc_image?' + new URLSearchParams({ path: p })).then((i) => burnImageRun(i))", iso)
        page.wait_for_selector("#try-note")

    def test_the_card_and_the_report(self):
        self.app()
        with self.page(self.server) as page:
            self.to_build(page)
            self.assertTrue(page.is_checked("#try-tick"))
            page.click("#start")
            page.wait_for_selector("#tried-line", timeout=240000)
            self.assertRegex(page.inner_text("#tried-line"), r"^The disc was tried: \d+ buttons and chapters pressed, 2 titles read to the end\.$")
            self.assertIn("Trying the disc", page.inner_text("#build-job .steps"))
            page.click("#tried-see")
            page.wait_for_selector(".tried-card .tried-hot")
            # every button of the disc, in its place, with what came, beside a list of the same
            want = page.evaluate("() => P().menus.reduce((n, m) => n + m.buttons.length, 0)")
            self.assertEqual((page.locator(".tried-hot.right").count(), page.locator("[data-row]").count()), (want, want))
            page.wait_for_function("() => [...document.querySelectorAll('.tried-body img')].every((i) => (i.loading = 'eager') && i.complete && i.naturalWidth > 0)")
            self.assertEqual(page.locator(".tried-body section[id=tr-faults]").count(), 0)
            self.assertIn("how it sounds", page.inner_text("#tr-unseen"))
            # a button of the picture, from the keyboard: its row, and from there the button in the project
            page.focus(".tried-hot[data-b='1']")
            page.keyboard.press("Enter")
            self.assertEqual(page.evaluate("document.activeElement.textContent"), "Open this button")
            self.assertEqual(page.locator("[data-row].on").count(), 1)
            page.keyboard.press("Enter")
            page.wait_for_function("() => document.querySelector('#modal').hidden && S.sel.view === 'menu' && S.element?.kind === 'button' && S.element.i === 1")
            # its undo is as it was: looking changed nothing
            self.assertEqual(page.evaluate("S.undo.length"), 0)
            # every part of the list on the left is there, and a chapter's picture opens the title there
            page.evaluate("() => select('build')")
            page.click("#tried-see")
            page.wait_for_selector(".tried-card")
            for k in page.locator("[data-go]").evaluate_all("(l) => l.map((b) => b.dataset.go)"):
                page.click(f"[data-go={k}]")
                self.assertTrue(page.locator(f"#tr-{k}").is_visible(), k)
            page.locator("button.tried-shot").nth(1).click()
            page.wait_for_function("() => document.querySelector('#modal').hidden && S.sel.view === 'title' && S.playhead[S.sel.id] > 0")
            # what starts first and the disc's name are set in the disc's settings
            for part in ("#tr-first", "#tr-disc"):
                page.evaluate("() => select('build')")
                page.click("#tried-see")
                page.click(f"{part} [data-to]")
                page.wait_for_function("() => document.querySelector('#modal').hidden && S.sel.view === 'disc'")

    def test_saved_and_every_picture(self):
        iso = self.built()
        with self.page(self.server) as page:
            self.ready(page)
            page.evaluate("(p) => openTried(p)", iso)
            page.click("#tried-save")
            page.wait_for_selector("#tried-saved [data-path]")
            saved = page.get_attribute("#tried-saved [data-path]", "data-path")
            self.assertEqual(os.path.dirname(saved), os.path.dirname(iso))
            page.click("#tried-every")
            page.wait_for_selector("#try-running")
            page.wait_for_selector(".tried-card #tried-head", timeout=240000)
            self.assertEqual(page.locator("#tried-every").count(), 0)

    def test_a_disc_with_a_fault_in_the_burn_dialog(self):
        iso = self.built()
        self.spoil(iso)
        with self.page(self.server) as page:
            self.ready(page)
            self.burn_dialog(page, iso)
            self.assertIn("has not been tried yet", page.inner_text("#try-note-line"))
            page.click("#bi-go")
            page.wait_for_selector("#try-note-see")
            self.assertIn("1 fault was found", page.inner_text("#try-note-line"))
            self.assertIn("Nothing was burned", page.inner_text("#bi-error"))
            self.assertTrue(page.is_disabled("#bi-go"))
            self.assertEqual(self.asked(), [])
            # the report: the fault on top; and back
            page.click("#try-note-see")
            page.wait_for_selector("#tr-faults")
            self.assertIn("is damaged", page.inner_text("#tr-faults li"))
            self.assertEqual(page.inner_text(".tried-nav button:first-child"), "Faults (1)")
            page.click("#tried-back")
            page.click("#burn-anyway")
            self.assertIn("will be burned as it is", page.inner_text("#try-note-line"))
            page.click("#bi-go")
            page.wait_for_selector("#bi-try-burned")
            self.assertEqual(len(self.asked()), 1)
            # the disc put back in, held against the image
            page.click("#bi-try-burned")
            page.wait_for_selector("#td-drives .hint")
            self.assertTrue(page.is_disabled("#fb-ok"))
            disc = os.path.join(self.volumes, "KIND", "VIDEO_TS")
            os.makedirs(disc)
            with open(os.path.join(disc, "VIDEO_TS.IFO"), "wb") as f:
                f.write(b"DVDVIDEO-VMG".ljust(2048, b"\0"))
            page.click("#td-look")
            page.wait_for_selector("#td-drives [aria-selected=true]")
            page.click("#fb-ok")
            page.wait_for_selector("#tr-faults", timeout=120000)
            self.assertIn("is not on it", page.inner_text("#tr-faults"))

    def test_a_build_that_burned(self):
        """The card offers to hold the burned disc against its image; only then."""
        self.app()
        ok, r, _ = self.job("build", {"kind": "disc", "fast": True, "device": "/dev/sr0"})
        self.assertTrue(ok, r)
        with self.page(self.server) as page:
            self.to_build(page)
            show = '(e) => { S.job = { id: "0", done: true, ok: true }; S.jobEvents = [e]; renderSidebar(); jobEnded("build", true, "", null); }'
            page.evaluate(show, {**r, "burned": False})
            page.wait_for_selector("#tried-see")
            self.assertEqual(page.locator("#tried-burned").count(), 0)
            page.evaluate(show, r)
            page.click("#tried-burned")
            page.wait_for_selector("#td-drives")
            self.assertIn(r["iso"], page.inner_text("#modal-body"))

    def test_a_build_that_was_not_burned(self):
        iso = self.built()
        self.spoil(iso)
        ok, r, _ = self.job("burn_image", {"path": iso, "device": "/dev/sr0"})
        self.assertFalse(ok)
        with self.page(self.server) as page:
            self.to_build(page)
            # (a build that burns ends in the same error; its events as the server gives them)
            page.evaluate("""(e) => { S.job = { id: "0", done: true, ok: false }; S.jobEvents = [{ event: "step", step: "try", message: "Trying the disc" }, e]; renderSidebar();
              jobEnded("build", false, e.message, e); }""", r)
            self.assertEqual(page.inner_text("#build-error-head"), "✕ Nothing was burned")
            self.assertIn("the image is kept", page.inner_text("#build-error"))
            page.click("#tried-see")
            page.wait_for_selector("#tr-faults")
            page.click("#tried-ok")
            page.evaluate("S.recorder = '/dev/sr0'")
            page.click("#burn-anyway")
            page.wait_for_selector("#try-note")
            self.assertIn("will be burned as it is", page.inner_text("#try-note-line"))
            page.click("#bi-go")
            page.wait_for_selector("#bi-state.bi-lane-state:has-text('✓')")
            self.assertEqual(len(self.asked()), 1)

    def test_told_in_the_windows_title(self):
        self.app()
        with self.page(self.server) as page:
            self.ready(page)
            said = page.evaluate("""() => { document.hasFocus = () => false; const out = [];
              window.webkit = { messageHandlers: { oncemoreNotify: { postMessage: (v) => out.push(JSON.parse(v).title) } } };
              jobEnded("build", false, "x", { code: "disc_faults", count: 2 }); out.push(document.title); delete window.webkit;
              window.dispatchEvent(new Event("focus")); return [...out, document.title]; }""")
            self.assertEqual(said, ["Nothing was burned: 2 faults", "Nothing was burned: 2 faults - KIND - oncemore", "KIND - oncemore"])

    def test_the_tick(self):
        self.app()
        with self.page(self.server) as page:
            self.to_build(page)
            for fmt, here in (("web", 0), ("mp4", 0), ("bluray", 1), ("avchd", 1), ("uhd", 1), ("dvd", 1)):
                page.select_option("#bformat", fmt)
                page.wait_for_function("([f, n]) => document.querySelector('#bformat').value === f && document.querySelectorAll('#try-tick').length === n", arg=[fmt, here])
            page.uncheck("#try-tick")
            page.click("#start")
            page.wait_for_selector("#tried-line", timeout=240000)
            self.assertEqual(page.inner_text("#tried-line"), "The disc was not tried.")
            self.assertNotIn("Trying the disc", page.inner_text("#build-job"))
            self.assertIs(page.evaluate("store.get('try_disc', true)"), False)
            # asked for after all
            page.click("#tried-see")
            page.wait_for_selector(".tried-card", timeout=120000)
            page.click("#tried-ok")

    def test_the_file_menu(self):
        iso = self.built()
        with self.page(self.server) as page:
            self.ready(page)
            self.assertTrue(page.evaluate("() => { const l = MENUBAR.find(([k]) => k === 'm_file')[1]; return l.indexOf('try_disc') === l.indexOf('burn_image') + 1; }"))
            page.evaluate("() => runCommand('try_disc')")
            row = page.locator("#td-list [data-pick$='KIND.iso']")
            row.wait_for()
            self.assertTrue(page.is_disabled("#fb-ok"))
            row.click()
            page.wait_for_selector("#td-see:not([hidden])")
            self.assertIn("It was tried before", page.inner_text("#td-chosen"))
            page.check("#td-previous")
            page.check("#td-compare")
            self.assertFalse(page.is_checked("#td-previous"))
            page.click("#fb-ok")
            page.wait_for_selector(".tried-card", timeout=120000)
            self.assertIn("Open project", page.inner_text("#tried-source"))
            page.click("#tried-ok")
            # what is no disc says so where it was asked
            with open(os.path.join(os.path.dirname(iso), "empty.iso"), "wb") as f:
                f.write(bytes(1 << 20))
            page.evaluate("() => runCommand('try_disc')")
            page.locator("#td-list [data-pick$='empty.iso']").dblclick()
            page.wait_for_selector("#try-error")
            self.assertIn("is not a disc image", page.inner_text("#try-error"))
            page.click("#try-other")
            page.wait_for_selector("#td-list [data-pick]")

    def test_playback_uses_disc_numbers_and_only_applicable_checks(self):
        self.app()
        movie = TRIED["titles"][0]
        second = dict(movie, number=2, angles=2, name={"en": "Second", "ja": "本編"})
        report = dict(TRIED, titles=[second, movie])
        with self.page(self.server, size=(1024, 640)) as page:
            self.ready(page)
            guide = page.locator("#tr-playback")
            page.evaluate("(r) => triedView(r, null)", report)
            guide.locator("summary").click()
            self.assertEqual(guide.locator("code").all_text_contents(), ["dvd://1", "dvd://0"])
            self.assertIn("--start=0", guide.inner_text())
            self.assertIn("VLC", guide.inner_text())
            self.assertIn("Angles × 2", guide.inner_text())
            for key in ("t1", "first", "t0"):
                guide.locator(f'[data-compare-go="{key}"]').click()
                self.assertTrue(page.evaluate("(s) => document.activeElement.matches(s)", f"#tr-{key} h3"))
            page.evaluate("(r) => triedView(r, null)", dict(report, kind="bluray"))
            guide.locator("summary").click()
            self.assertIn("Blu-ray", guide.inner_text())
            self.assertNotIn("dvd://", guide.inner_text())
            self.assertEqual(guide.locator("button").all_text_contents(), ["Second"])
            page.evaluate("(r) => triedView(r, null)", dict(TRIED, kind="bluray"))
            self.assertEqual(guide.count(), 0)
            self.assertEqual(page.evaluate("S.undo.length"), 0)

    def test_in_japanese_and_small(self):
        iso = self.built()
        p = self.read(os.path.dirname(os.path.dirname(iso)))
        with self.page(self.server, lang="ja-JP", size=(1024, 640)) as page:
            self.ready(page)
            page.evaluate("() => { P().disc.label = 'OTHER'; commit(() => {}); }")
            page.evaluate("() => flushSave()")
            page.evaluate("(p) => openTried(p)", iso)
            page.wait_for_selector("#tried-changed")
            self.assertRegex(page.inner_text("#tried-head"), "^ディスクを試しました。")
            self.assertIn("プロジェクトが変わっています", page.inner_text("#tried-changed"))
            page.click("#tr-playback summary")
            self.assertIn("再生開始位置", page.inner_text("#tr-playback"))
            self.assertIn("dvd://0", page.inner_text("#tr-playback"))
            # (names of the project may be in any script; the page's own words are Japanese)
            words = page.evaluate("""() => [...document.querySelectorAll('.tried h2, .tried h3, .tried th, .tried .hint:not(.mono), .tried-state, .tried li > span, .tried-card .dlg-buttons button:not(#tried-ok)')]
              .filter((e) => e.childElementCount === 0 && e.textContent.trim()).map((e) => e.textContent.trim())""")
            names = {t.get("name", t["id"]) for t in p["titles"]}
            self.assertEqual([w for w in words if not re.search("[ぁ-んァ-ヶ一-龠]", w) and w not in names], [])
            self.assertEqual(page.evaluate("() => { const b = document.querySelector('.tried-body'); return b.scrollWidth - b.clientWidth; }"), 0)
            self.assertTrue(page.locator("#tried-ok").is_visible())

    def test_no_words_over_another_button(self):
        """What came is written beside a button, in it, or not at all, as there is room: rows of pictures, columns, thirty numbers."""
        self.app()

        def menu(k, boxes):
            return {"id": f"m{k}", "name": {"en": f"Menu {k}", "ja": f"Menu {k}"}, "picture": None, "buttons": [
                {"id": f"b{i}", "label": f"B{i}", "x": x, "y": y, "w": w, "h": h, "state": "right", "came": {"en": f"The recital of the autumn, chapter {i}", "ja": "x"}}
                for i, (x, y, w, h) in enumerate(boxes)]}
        r = {**TRIED, "menus": [menu(1, [(10, 20 + 12 * i, 20, 8) for i in range(5)]),                              # a column of words
                                menu(2, [(12 + 26 * (i % 3), 18 + 34 * (i // 3), 23, 28) for i in range(6)]),       # rows of pictures
                                menu(3, [(5 + 15 * (i % 6), 8 + 16 * (i // 6), 6, 7) for i in range(30)]),          # thirty numbers
                                menu(4, [(70, 20, 25, 8), (12, 80, 14, 8), (30, 80, 14, 8)])]}                      # at the right, and side by side
        with self.page(self.server) as page:
            self.ready(page)
            page.evaluate("(r) => triedView(r, false)", r)
            page.wait_for_selector(".tried-hot")
            wrong = page.evaluate("""() => [...document.querySelectorAll('.tried-picture')].flatMap((p) => {
              const box = (e) => e.getBoundingClientRect(), all = p.getBoundingClientRect();
              const over = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
              const hot = [...p.querySelectorAll('.tried-hot')], out = [];
              hot.forEach((h, i) => { const s = box(h.querySelector('span'));
                if (s.left < all.left - 1 || s.right > all.right + 1 || s.width < 8) out.push(`${h.className} ${i} leaves the picture`);
                hot.forEach((o, k) => { if (k !== i && (over(s, box(o)) || over(s, box(o.querySelector('span'))))) out.push(`${h.className} ${i} over ${k}`); }); });
              return out; })""")
            self.assertEqual(wrong, [])
            kinds = page.evaluate("() => [...document.querySelectorAll('.tried-picture')].map((p) => [...new Set([...p.querySelectorAll('.tried-hot')].map((b) => ['left', 'in', 'small'].find((c) => b.classList.contains(c)) || 'right'))].sort())")
            self.assertEqual(kinds, [["right"], ["in"], ["small"], ["left", "right", "small"]])

    def test_the_queue_says_it(self):
        self.app()
        with self.page(self.server) as page:
            self.to_build(page)
            page.click("#queue-add")
            page.wait_for_selector(".q-tried [data-tried]", timeout=240000)
            page.click(".q-tried [data-tried]")
            page.wait_for_selector(".tried-card")


if __name__ == "__main__":
    unittest.main()
