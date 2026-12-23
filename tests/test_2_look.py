"""The look of 2.0 as it is painted (DECISIONS §495): one yellow button at a time, what is chosen, what the
keyboard is on, what can be read and what can be pressed. The rules in the files themselves (tokens, contrast,
yellow, icons) are tests/test_gui.py: TestDesignSystem."""

import colorsys
import os
import re
import shutil
import unittest

from tests import press_all
from tests.engine20 import ROOT, Case, main

YELLOW = "rgb(255, 212, 0)"

# the enabled buttons with the next step's ground that a person can see, not under a dialog's scrim
YELLOWS = """() => [...document.querySelectorAll("button")].filter((b) => {
    const r = b.getBoundingClientRect();
    if (b.disabled || !r.width || !b.checkVisibility() || getComputedStyle(b).backgroundColor !== "%s") return false;
    const at = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
    return at && b.contains(at);
  }).map((b) => b.id || b.textContent.trim())""" % YELLOW

# WCAG contrast of an element's text on what is painted behind it (washes with an alpha are laid over each other)
CONTRAST = """(sel) => {
  const e = document.querySelector(sel);
  const rgba = (c) => { const v = c.match(/[\\d.]+/g).map(Number); return v.length > 3 ? v : [...v, 1]; };
  const over = (a, b) => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const layers = [];
  for (let x = e; x; x = x.parentElement) { const c = rgba(getComputedStyle(x).backgroundColor); if (c[3]) layers.push(c); if (c[3] === 1) break; }
  const ground = layers.reverse().reduce((under, c) => over(c, under), [255, 255, 255, 1]);
  const lum = (c) => { const [r, g, b] = c.map((v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const a = lum(over(rgba(getComputedStyle(e).color), ground)), b = lum(ground);
  return (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
}"""

LOOK = "([theme, skin]) => { store.set('theme', theme); store.set('skin', skin); applyTheme(); }"


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class TestLook(Case):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import tempfile
        cls.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-2-look-"))
        cls.addClassCleanup(shutil.rmtree, cls.dir, True)
        press_all.make(cls.dir)

    def open(self, page, js):
        page.wait_for_function("() => S.project && document.querySelector('#p-right')")
        page.evaluate("(js) => (0, eval)(js)", js)

    def yellow(self, page, *want):
        """Wait until these are the yellow buttons (a ground changes over 120 ms, so not at once)."""
        page.wait_for_function("(want) => JSON.stringify((%s)()) === JSON.stringify(want)" % YELLOWS, arg=list(want))

    @staticmethod
    def yellow_gone(page):
        page.wait_for_function("""() => ![...document.querySelectorAll("button.primary")].some((b) =>
          getComputedStyle(b).backgroundColor === "%s")""" % YELLOW)

    def test_one_yellow_button(self):
        """One enabled yellow button at most, wherever one is, and it is the one to press next."""
        empty = self.folder()
        with self.page(self.serve(empty)) as page:
            page.wait_for_selector("#np-empty")
            self.yellow(page, "np-empty")
            page.hover("#np-empty")
            page.wait_for_function("() => getComputedStyle(document.querySelector('#np-empty')).backgroundColor === 'rgb(255, 224, 77)'")
            page.mouse.move(0, 0)
            page.click("#np-empty")
            page.wait_for_function("() => S.project && !document.querySelector('.np-dialog')")
            # an empty project: its first file is the next step, with the Build panel open too
            first = page.inner_text("[data-open-view=files]")
            self.yellow(page, first)
            self.open(page, "S.leftTab = 'build'; renderSidebar()")
            page.wait_for_selector("button.build-go")
            self.yellow(page, first)
        with self.page(self.serve(self.dir)) as page:
            for name in ("t1", "main", "button", "build", "flow", "assistant"):
                self.open(page, press_all.VIEWS[name])
                self.assertLessEqual(len(page.evaluate(YELLOWS)), 1, name)
            self.open(page, "S.assistOpen=false;renderAssist();" + press_all.VIEWS["build"])      # (open, it lies over the panel)
            page.wait_for_selector("button.build-go")
            page.wait_for_function("() => (%s)().length === 1" % YELLOWS)
            # the assistant says Build too: the panel's own button is the one (the line stays as it is put here: a
            # late answer about the disc's links drew it anew)
            page.evaluate("""() => { renderAssist = () => {}; document.querySelector(".as-line").innerHTML = '<button class="primary" id="as-test" data-next="ws_build">Build</button>'; }""")
            self.yellow(page, "start")
            # a question of a running job: its answer, and the page's own steps are quiet
            page.evaluate("() => { jobAsk('Stop it?', 'Stop', 'Go on'); }")
            page.wait_for_selector("#job-ask-yes")
            self.yellow(page, "job-ask-yes")
            page.click("#job-ask-no")
            # what cannot be pressed yet is not yellow
            page.evaluate("() => { for (const b of document.querySelectorAll('button.primary')) b.disabled = true; }")
            self.yellow_gone(page)

    def test_focus_is_seen(self):
        """Every stop of the Tab key has a ring of 2 px in the focus colour, once round the whole window. (The status
        bar's come last: WebKit, which leaves the buttons out, was at them after 45 presses, Chromium was not; §507)"""
        with self.page(self.serve(self.dir)) as page:
            self.open(page, press_all.VIEWS["button"])
            page.wait_for_selector("#inspector input")
            seen, bad = set(), []
            for _ in range(600):
                page.keyboard.press("Tab")
                got = page.evaluate("""() => { const e = document.activeElement, s = getComputedStyle(e);
                  const ring = getComputedStyle(document.documentElement).getPropertyValue("--c-focus").trim();
                  const probe = document.createElement("i"); probe.style.color = ring; document.body.append(probe);
                  const want = getComputedStyle(probe).color; probe.remove();
                  const been = (window.__been ||= new WeakSet()), again = been.has(e); been.add(e);
                  return e === document.body ? null : [e.id || e.className || e.tagName, s.outlineStyle !== "none" && parseFloat(s.outlineWidth) >= 2 && s.outlineColor === want, again]; }""")
                if got and got[2]:
                    break
                if got:
                    seen.add(got[0])
                    if not got[1]:
                        bad.append(got[0])
            else:
                self.fail("the Tab key did not come round")
            self.assertGreater(len(seen), 10)
            self.assertIn("st-issues", seen)
            self.assertEqual(bad, [])

    def test_chosen_can_be_read(self):
        """The chosen row's name and a subtitle's words on its clip: 4.5:1 as painted, in Dark and in Light (1.6
        had 1.6:1 for the row in Light and 2.1:1 for the clip)."""
        with self.page(self.serve(self.dir)) as page:
            for theme in ("dark", "light"):
                page.wait_for_function("() => S.project")
                page.evaluate(LOOK, [theme, "modern"])
                self.open(page, press_all.VIEWS["button"])
                for sel in (".proj-table .prow.active .nm, .prow.active", ".layer-row.selected .nm", ".layer-row.selected .to"):
                    page.wait_for_selector(sel, state="attached")
                    self.assertGreaterEqual(page.evaluate(CONTRAST, sel), 4.5, f"{theme}: {sel}")
                self.open(page, press_all.VIEWS["t1"])
                page.wait_for_selector(".tl-clip.sub", state="attached")
                self.assertGreaterEqual(page.evaluate(CONTRAST, ".tl-clip.sub"), 4.5, theme)

    def test_targets(self):
        """In the smallest window every button is 24 px each way, or a circle of 24 px about its middle meets no
        other button's (WCAG 2.2, 2.5.8)."""
        with self.page(self.serve(self.dir), size=(960, 572)) as page:
            for name in ("t1", "button", "build"):
                self.open(page, press_all.VIEWS[name])
                page.wait_for_function("() => document.querySelectorAll('button').length > 20")
                bad = page.evaluate("""() => {
                  const all = [...document.querySelectorAll("button")].filter((b) => b.checkVisibility() && !b.closest(".stage-wrap, #stage"))
                    .map((b) => [b, b.getBoundingClientRect()])
                    .filter(([b, r]) => r.width && r.height && b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)));
                  const mid = (r) => [r.x + r.width / 2, r.y + r.height / 2], out = [];
                  for (const [b, r] of all) {
                    if (r.width >= 23.5 && r.height >= 23.5) continue;
                    const [x, y] = mid(r);
                    for (const [o, q] of all) {
                      if (o === b) continue;
                      const small = q.width < 23.5 || q.height < 23.5, [u, v] = mid(q);
                      // (a small one has its circle; a large one is its own box)
                      const near = small ? Math.hypot(u - x, v - y) < 23.5
                        : Math.hypot(Math.max(q.x - x, 0, x - q.right), Math.max(q.y - y, 0, y - q.bottom)) < 11.5;
                      if (near) { out.push(`${b.id || b.className || b.title} ${Math.round(r.width)}x${Math.round(r.height)} | ${o.id || o.className || o.title}`); break; }
                    }
                  }
                  return out; }""")
                self.assertEqual(bad, [], name)

    def test_the_new_project_dialog_holds_its_parts(self):
        """Nothing stands out of the dialog, in both languages (the list of templates did), and no answer breaks in two."""
        d = self.folder()
        for lang in ("en-US", "ja-JP"):
            with self.page(self.serve(d), lang=lang) as page:
                page.wait_for_selector("#np-tpl:not([hidden])")
                self.assertEqual(page.evaluate("""() => { const box = document.querySelector(".np-dialog").getBoundingClientRect();
                  return [...document.querySelectorAll(".np-dialog fieldset *, .np-dialog .dlg-buttons *")].filter((e) => {
                    const r = e.getBoundingClientRect(); return r.width && (r.right > box.right - 8 || r.left < box.left); }).map((e) => e.id || e.tagName); }"""), [], lang)
                self.assertEqual(page.evaluate("""() => [...document.querySelectorAll(".np-dialog button")].filter((b) =>
                  b.getBoundingClientRect().height > 34).map((b) => b.id)"""), [], lang)

    def test_whole_in_the_smallest_window(self):
        """960 x 572 in Japanese: New Project with its answer in sight, and a menu's picture within its frame."""
        with self.page(self.serve(self.folder()), lang="ja-JP", size=(960, 572)) as page:
            page.wait_for_selector("#np-tpl:not([hidden])")
            box = page.locator(".np-dialog").bounding_box()
            self.assertGreaterEqual(box["y"], 0)
            self.assertLessEqual(box["y"] + box["height"], 572)
        with self.page(self.serve(self.dir), lang="ja-JP", size=(960, 572)) as page:
            self.open(page, press_all.VIEWS["main"])
            page.wait_for_selector("#stage")
            wrap, stage = page.locator(".stage-wrap").bounding_box(), page.locator("#stage").bounding_box()
            self.assertGreaterEqual(stage["x"], wrap["x"])
            self.assertLessEqual(stage["x"] + stage["width"], wrap["x"] + wrap["width"])

    def test_less_motion(self):
        """With the system's "reduce motion" nothing moves: what flashes is lit and still."""
        with self.page(self.serve(self.dir), reduced_motion="reduce") as page:
            self.open(page, press_all.VIEWS["build"])
            page.evaluate("() => { preferencesBox(); jobAsk('Stop it?', 'Stop', 'Go on'); }")
            page.wait_for_selector("#job-ask-yes")
            moving = "() => document.getAnimations().filter((a) => a.effect.getComputedTiming().duration > 0 && a.animationName !== 'lit').map((a) => a.animationName || a.transitionProperty)"
            self.assertEqual(page.evaluate(moving), [])
            spin = page.evaluate("""() => { const i = document.createElement("i"); i.className = "spinner"; document.body.append(i);
              const n = i.getAnimations().length; i.remove(); return n; }""")
            self.assertEqual(spin, 0)

    def test_dark_when_nothing_is_chosen(self):
        with self.page(self.serve(self.dir), color_scheme="light") as page:
            page.wait_for_function("() => S.project")
            self.assertIsNone(page.evaluate("document.documentElement.dataset.theme ?? null"))
            page.evaluate("() => preferencesBox()")
            self.assertEqual(page.input_value("#pref-theme"), "dark")
            page.select_option("#pref-theme", "auto")
            page.wait_for_function("() => document.documentElement.dataset.theme === 'light'")

    def test_the_mac_is_told(self):
        """The Mac app's window follows the page: told at the start, and at each change."""
        s = self.serve(self.dir)
        with self.page(s) as page:
            page.add_init_script("""window.__look = [];
              window.webkit = { messageHandlers: { oncemoreLook: { postMessage: (v) => window.__look.push(v) } } };""")
            page.reload()
            page.wait_for_function("() => S.project && window.__look.length")
            self.assertEqual(set(page.evaluate("window.__look")), {"dark"})
            page.evaluate("() => { runCommand('theme'); }")
            page.wait_for_function("() => window.__look.at(-1) === 'light'")
            # Auto is told as Auto, whatever the system has: held to a look, the window would hide the system's
            page.evaluate("() => { store.set('theme', 'auto'); applyTheme(); }")
            page.wait_for_function("() => window.__look.at(-1) === 'auto'")
        with open(os.path.join(ROOT, "macos", "Oncemore", "main.swift"), encoding="utf-8") as f:
            swift = f.read()
        self.assertIn('add(self, name: "oncemoreLook")', swift)
        self.assertIn('look == "auto" ? nil', swift)
        self.assertRegex(swift, r'message\.name == "oncemoreLook"[^}]*setLook\(')
        # its ground is the page's
        with open(os.path.join(ROOT, "oncemore", "gui", "static", "tokens.css"), encoding="utf-8") as f:
            h, s, li = map(float, re.search(r'data-theme="light"\] \{[^}]*?--c-bg-0: hsl\((\S+) (\S+)% calc\((\S+)% \+', f.read()).groups())
        light = tuple(round(x * 255) for x in colorsys.hls_to_rgb(h / 360, li / 100, s / 100))
        self.assertIn("srgbRed: 0x%02x / 255.0, green: 0x%02x / 255.0, blue: 0x%02x / 255.0" % light, swift)


if __name__ == "__main__":
    main()
