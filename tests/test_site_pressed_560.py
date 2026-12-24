"""The site as a person uses it (DECISIONS §560): the television's keys, its picture and its films, the race, what is
copied, and no page wider than a phone. In Chromium, and in WebKit, which every browser of an iPhone is."""

import functools
import http.server
import json
import os
import re
import tempfile
import threading
import unittest

from tests import test_gui

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

DISCS = ("curtain", "headline", "horizon", "candle")


class Ranges(http.server.SimpleHTTPRequestHandler):
    """A film is read from its middle, as GitHub Pages lets one."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        asked = re.match(r"bytes=(\d+)-(\d*)$", self.headers.get("Range") or "")
        path = self.translate_path(self.path)
        if not asked or not os.path.isfile(path):
            return super().do_GET()
        size = os.path.getsize(path)
        first, last = int(asked[1]), min(int(asked[2] or size - 1), size - 1)
        self.send_response(206)
        for name, value in (("Content-Type", self.guess_type(path)), ("Accept-Ranges", "bytes"),
                            ("Content-Range", f"bytes {first}-{last}/{size}"), ("Content-Length", str(last - first + 1))):
            self.send_header(name, value)
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(first)
            try:
                self.wfile.write(f.read(last - first + 1))
            except (BrokenPipeError, ConnectionResetError):
                pass


#: presses every button of every page of a disc in three ways and says what is wrong; `menu` is the disc's menu.json
PRESSED = """async ([name, lang, menu]) => {
  const tv = document.getElementById("tv"), q = (s) => tv.querySelector(s), wrong = [], film = q("video");
  const until = async (what, f) => { for (let i = 0; i < 400; i++) { if (f()) return true; await new Promise((r) => setTimeout(r, 25)); } wrong.push(what); return false; };
  const at = () => q(".page").getAttribute("src").split("/").pop()[0], on = () => tv.classList.contains("playing");
  const chosen = () => q(".say b")?.textContent, key = (k) => q(`[data-key="${k}"]`).click();
  const typed = (k) => q(".screen").dispatchEvent(new KeyboardEvent("keydown", { key: ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"][k] || { ok: "Enter", menu: "m" }[k], bubbles: true, cancelable: true }));
  q(`[data-disc="${name}"]`).click();
  if (!await until(name + " does not come", () => q(".page").src.includes(`/${name}-${lang}/a.webp`) && chosen() === menu.a.buttons[menu.a.first].label)) return wrong;
  if (q(`[data-disc="${name}"]`).getAttribute("aria-pressed") !== "true") wrong.push(name + " is not marked");
  // (the first page, then through the buttons that lead there)
  const way = { a: [] }, pages = ["a"], to = (p) => { if (on()) key("menu"); if (at() !== "a") key("menu"); if (at() !== "a") wrong.push("the menu key leaves " + at()); way[p].forEach((i) => q(".hits").children[i].click()); };
  let pressed = 0;
  while (pages.length) {
    const p = pages.shift(), buttons = menu[p].buttons;
    for (const [i, b] of buttons.entries()) {
      const what = `${name} ${p} ${b.label}`, [act, dest] = b.do.split(":");
      for (const press of [key, typed]) {
        for (let k = 0; k < 4; k++) {
          to(p); const e = q(".hits").children[i];
          e.dispatchEvent(new PointerEvent("pointerenter", { pointerType: "mouse" }));       // (the mouse over it chooses it)
          if (chosen() !== b.label) wrong.push(`${what}: ${chosen()} is chosen`);
          press(k);
          if (chosen() !== buttons[b.go[k]].label) wrong.push(`${what}, key ${k}: ${chosen()}`);
        }
      }
      for (const press of [() => q(".hits").children[i].click(), () => { q(".hits").children[i].dispatchEvent(new PointerEvent("pointerenter", { pointerType: "mouse" })); typed("ok"); }]) {
        to(p); press(); pressed++;
        if (act === "page") {
          if (at() !== dest || on()) wrong.push(`${what} leads to ${at()}`);
          if (!(dest in way)) { way[dest] = [...way[p], i]; pages.push(dest); }
          continue;
        }
        const second = 3 * (act === "chapter" ? +dest : act === "title" ? 2 * dest.slice(1) - 2 : 0);
        if (!on()) { wrong.push(what + " plays nothing"); continue; }
        if (!q(".osd").classList.contains("on")) wrong.push(what + ": nothing says what plays");
        await until(`${what}: the film is at ${film.currentTime}, not at ${second}`, () => film.readyState > 1 && !film.seeking && film.currentTime >= second - 0.1 && film.currentTime < second + 2.5);
        typed("menu");
        if (on() || at() !== p || chosen() !== b.label) wrong.push(`${what}: back at ${at()} ${chosen()}`);
      }
    }
  }
  return [pressed, ...wrong];
}"""


@unittest.skipUnless(sync_playwright, "needs playwright")
class Pressed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.test_site import site_help
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.out = folder.name
        site_help.build(cls.out)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Ranges, directory=cls.out))
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{server.server_port}/"

    def page(self, p, path, **more):
        """A page of the site; a word of it that fails, and whatever it asks another server for, fails the test"""
        browser = test_gui.TestGuiBrowser.launch(self, p)
        page = browser.new_context(**{"viewport": {"width": 1280, "height": 800}, **more}).new_page()
        self.wrong = []
        page.on("pageerror", lambda e: self.wrong.append(str(e)))
        page.on("request", lambda r: r.url.startswith((self.base, "data:", "blob:")) or self.wrong.append("asks for " + r.url))
        page.on("response", lambda r: r.status < 400 or self.wrong.append(f"{r.status} {r.url}"))
        page.add_init_script("""window.copied = []; Object.defineProperty(navigator, "clipboard", { value: { writeText: async (t) => void window.copied.push(t) } });
            Object.defineProperty(navigator, "share", { value: undefined, configurable: true });""")
        page.goto(self.base + path)
        return page

    def test_the_television(self):
        with sync_playwright() as p:
            for lang, path in (("en", ""), ("ja", "ja/")):
                page = self.page(p, path)
                self.assertTrue(page.evaluate("""document.createElement("video").canPlayType('video/mp4; codecs="avc1.4D401F"')"""),
                                "this browser plays no H.264, which the films are: Playwright 1.57 or newer (§562)")
                for name in DISCS:
                    with open(os.path.join(self.out, "menus", f"{name}-{lang}", "menu.json"), encoding="utf-8") as f:
                        menu = json.load(f)
                    pressed, *wrong = page.evaluate(PRESSED, [name, lang, menu])
                    self.assertEqual(wrong, [], (lang, name))
                    self.assertGreaterEqual(pressed, 2 * len(menu["a"]["buttons"]))
                self.assertEqual(self.wrong, [])
                page.context.browser.close()

    def test_the_television_from_the_keyboard(self):
        """Tab reaches it, and the page does not scroll under the arrow keys while it has them."""
        with sync_playwright() as p:
            page = self.page(p, "ja/")
            page.locator("#tv .say b").wait_for()
            page.evaluate("document.querySelector('#tv .screen').focus({ preventScroll: true })")      # (the page is still, then)
            before, first = page.evaluate("scrollY"), page.locator("#tv .say b").text_content()
            page.keyboard.press("ArrowRight")
            page.wait_for_function("(x) => document.querySelector('#tv .say b').textContent !== x", arg=first)
            page.keyboard.press("ArrowDown")
            self.assertEqual(page.evaluate("scrollY"), before)
            page.keyboard.press("Tab")                                # (and leaves it again)
            self.assertFalse(page.evaluate("document.activeElement.matches('#tv .screen')"))
            self.assertEqual(self.wrong, [])
            page.context.browser.close()

    def test_a_disc_that_does_not_load_is_said(self):
        with sync_playwright() as p:
            page = self.page(p, "")
            page.locator("#tv .say b").wait_for()
            page.route("**/menus/candle-en/menu.json", lambda r: r.abort())
            said = json.loads(page.locator("#tv").get_attribute("data-words"))["lost"]
            page.locator('[data-disc="candle"]').click()
            page.wait_for_function("(x) => document.querySelector('#tv .say').textContent === x", arg=said)
            page.unroute("**/menus/candle-en/menu.json")              # (asked for again when it is chosen again)
            page.locator('[data-disc="candle"]').click()
            page.wait_for_function("document.querySelector('#tv .page').src.includes('/candle-en/')")
            page.context.browser.close()

    def test_the_race_takes_as_long_as_it_did(self):
        with sync_playwright() as p:
            page = self.page(p, "ja/")
            takes = page.evaluate("[...document.querySelectorAll('#race .lane')].map((l) => +l.dataset.takes)")
            self.assertEqual(takes, [8.353, 0.704])
            # (its clock goes a hundred times as fast here)
            page.evaluate("""() => { const real = performance.now.bind(performance), t0 = real(), frame = requestAnimationFrame.bind(window);
              performance.now = () => t0 + 100 * (real() - t0); window.requestAnimationFrame = (f) => frame(() => f(performance.now())); }""")
            page.locator("#race button").click()
            self.assertTrue(page.evaluate("document.querySelector('#race').classList.contains('runs') || !document.querySelector('#race button').disabled"))
            page.wait_for_function("!document.querySelector('#race button').disabled")
            self.assertEqual(page.locator("#race output").all_text_contents(), ["8.35秒", "0.70秒"])
            self.assertEqual(page.evaluate("[...document.querySelectorAll('#race i')].map((i) => +(+i.style.getPropertyValue('--part')).toFixed(3))"), [1, 0.084])
            self.assertEqual(self.wrong, [])
            page.context.browser.close()

    def test_what_is_copied(self):
        with sync_playwright() as p:
            for path, contents in (("", "https://kajisho5.github.io/oncemore/ai/ "), ("ja/", "https://kajisho5.github.io/oncemore/ja/ai/ ")):
                page = self.page(p, path)
                button = page.locator("[data-copy-of]")
                was = button.text_content()
                button.click()
                page.wait_for_function("window.copied.length === 1")
                self.assertIn(contents, page.evaluate("copied[0]"))
                self.assertEqual(button.text_content(), button.get_attribute("data-done"))
                page.wait_for_function("(x) => document.querySelector('[data-copy-of]').textContent === x", arg=was)
                page.locator(".share [data-copy]").click()
                page.wait_for_function("window.copied.length === 2")
                self.assertEqual(page.evaluate("copied[1]"), "https://kajisho5.github.io/oncemore/" + path)
                page.context.browser.close()
            page = self.page(p, "ja/help/")
            page.locator("#chapters").evaluate("(e) => e.closest('section').querySelector('.copy button').click()")
            page.wait_for_function("window.copied.length === 1")
            text = page.evaluate("copied[0]")
            self.assertIn("https://kajisho5.github.io/oncemore/ja/help/#titles", text.split("\n")[0])
            self.assertIn("ここにチャプター", text)
            self.assertNotIn(page.locator("#titles .copy button").text_content(), text)
            page.context.browser.close()

    def test_no_page_is_wider_than_a_phone(self):
        with sync_playwright() as p:
            for width in (390, 320):
                page = self.page(p, "", viewport={"width": width, "height": 780}, has_touch=True)
                for path in ("", "ja/", "help/", "ja/help/", "updates/", "ja/updates/", "ai/", "ja/ai/", "ja/ai/chapters/"):
                    page.goto(self.base + path)
                    self.assertEqual(page.evaluate("document.documentElement.scrollWidth"), width, path)
                    if path in ("", "ja/"):
                        # (what a finger presses is as large as a finger)
                        small = page.evaluate("""[...document.querySelectorAll("button, a.button")].filter((b) => b.offsetParent && !b.closest(".hits"))
                            .map((b) => [b.textContent.trim() || b.getAttribute("aria-label"), b.getBoundingClientRect()]).filter(([, r]) => r.width < 40 || r.height < 40).map(([t, r]) => [t, r.width, r.height])""")
                        self.assertEqual(small, [], (width, path))
                self.assertEqual(self.wrong, [])
                page.context.browser.close()


if __name__ == "__main__":
    unittest.main()
