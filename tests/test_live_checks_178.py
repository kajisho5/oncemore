"""The app with ordinary long inputs (DECISIONS §364, §365): the status bar
says the menu warnings validate and build give (texts and buttons drawn off
the picture), from the same check; a long title name is cut with "…" in the
next-step hint and under the Monitor, so the project list keeps its rows."""

import json
import os
import shutil
import tempfile
import unittest

from oncemore.scaffold import sample_project

from .test_gui import MEDIA_TOOLS, GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

EN300 = ("The Quick Brown Fox Jumps Over The Lazy Dog " * 8)[:300]
JA300 = ("さくら幼稚園の発表会二〇二六年冬のお遊戯とうた" * 14)[:300]
OFF = "is drawn partly off the picture"
OFF_JA = "画面からはみ出しています"      # (the page says a warning in its own language; §510)


class _Sample(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-178x3-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        with open(os.path.join(self.dir, "project.oncemore.json"), encoding="utf-8") as f:
            self.data = json.load(f)

    def put(self, data):
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)
        return r

    def long_menu(self):
        data = json.loads(json.dumps(self.data))
        data["menus"][0]["texts"][0]["text"] = EN300
        return data


@unittest.skipUnless(MEDIA_TOOLS, "needs ffmpeg with drawtext")
class LiveChecks(_Sample):
    def test_menu_check_gives_what_validate_gives(self):
        code, r = self.s.call("/api/menu_check", "POST", {})
        self.assertEqual(code, 200, r)
        self.assertEqual((r["issues"], r["warnings"]), ([], []))      # (the sample is clean)
        saved = self.put(self.long_menu())
        code, r = self.s.call("/api/menu_check", "POST", {})
        self.assertEqual(code, 200, r)
        self.assertEqual(r["rev"], saved["rev"])
        self.assertEqual(len(r["warnings"]), 1, r)
        self.assertIn(OFF, r["warnings"][0])
        # the very words of Check (validate): the same server check
        code, v = self.s.call("/api/validate", "POST", {})
        self.assertEqual(code, 200, v)
        self.assertIn(r["warnings"][0], v["summary"]["warnings"])
        # (asked again for the same menus: the answer kept)
        self.assertEqual(self.s.call("/api/menu_check", "POST", {})[1]["warnings"], r["warnings"])


# the texts that can be pressed (§469) that their place cuts, and whose title does not have them whole
CUT = """() => [...document.querySelectorAll("[data-seen]")].filter((e) => e.offsetParent && e.textContent.trim())
  .filter((e) => { for (let x = e, k = 0; x && k < 2; x = x.parentElement, k++)
    if (x.scrollWidth > x.clientWidth + 1 && x.clientWidth && getComputedStyle(x).textOverflow === "ellipsis") return true; return false; })
  .filter((e) => !e.title.includes(e.textContent.trim().slice(0, 40)))
  .map((e) => e.dataset.seen + ": " + e.textContent.trim().slice(0, 60))"""


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
@unittest.skipUnless(MEDIA_TOOLS, "needs ffmpeg with drawtext")
class LongNamesInTheApp(_Sample):
    MEASURE = """() => {
      const n = document.querySelector('#next-step .next-text');
      const scroller = (e) => { for (let a = e.parentElement; a; a = a.parentElement) {
        const o = getComputedStyle(a).overflowY; if (o === 'auto' || o === 'scroll') return a; } return document.body; };
      const rows = [...document.querySelectorAll('.nav-item.prow')];
      const seen = rows.filter((e) => { const r = e.getBoundingClientRect(), c = scroller(e).getBoundingClientRect();
        return r.height > 0 && r.top >= c.top - 1 && r.bottom <= c.bottom + 1; });
      const m = document.querySelector('.monitor-extra .meta-line');
      return { hint: n.getBoundingClientRect().height, hintLine: parseFloat(getComputedStyle(n).lineHeight),
               hintText: n.textContent, hintTitle: n.title, rows: rows.length, seen: seen.length,
               meta: m.getBoundingClientRect().height, metaLine: parseFloat(getComputedStyle(m).lineHeight),
               metaTitle: m.querySelector('b').title };
    }"""

    def test_long_title_names_and_menu_warnings(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            for name, locale, off in ((EN300, "en-US", OFF), (JA300, "ja-JP", OFF_JA)):
                data = self.long_menu()
                data["titles"][1]["name"] = name      # (t2 has no chapters: the hint names it)
                self.put(data)
                for w, h in ((1024, 700), (1400, 900)):
                    with self.subTest(name=name[:3], size=(w, h)):
                        page = browser.new_page(viewport={"width": w, "height": h}, locale=locale)
                        errors = []
                        page.on("pageerror", lambda e: errors.append(str(e)))
                        page.goto(f"{self.s.base}/#token={self.s.app.token}")
                        page.wait_for_selector(".nav-item[data-view=title][data-id=t2]", timeout=120000)
                        page.evaluate("document.querySelector('.nav-item[data-view=title][data-id=t2]').click()")
                        page.wait_for_selector("#next-step .next-text")
                        page.wait_for_selector(".monitor-extra .meta-line", timeout=60000)
                        m = page.evaluate(self.MEASURE)
                        # the hint: the name cut, the whole sentence in its title
                        self.assertIn("…", m["hintText"])
                        self.assertNotIn(name, m["hintText"])
                        self.assertIn(name, m["hintTitle"])
                        self.assertLessEqual(m["hint"], 3.5 * m["hintLine"], m)
                        # the project list keeps every row in sight
                        self.assertEqual(m["seen"], m["rows"], m)
                        # the name under the Monitor: one line, whole in its title
                        self.assertLessEqual(m["meta"], 1.5 * m["metaLine"], m)
                        self.assertEqual(m["metaTitle"].split("\n")[0], name)
                        # (and so is every text that can be pressed and is cut; §470)
                        self.assertEqual(page.evaluate(CUT), [])
                        # the status bar: the menu text off the picture, said (in the page's language: §514)
                        page.wait_for_selector("#st-warnings", timeout=120000)
                        page.click("#st-warnings")
                        page.wait_for_selector(f"#modal-body li:has-text('{off}')")
                        self.assertEqual(errors, [])
                        page.close()
            browser.close()


if __name__ == "__main__":
    unittest.main()
