"""Every view, point by point (DECISIONS §471): what is under each point of a grid, 8 pixels apart, is
something a press does something with, or is on the list below of what only says something. A picture, a line
or a word that looks as if it could be pressed and cannot fails here, before a person finds it."""
import json
import os
import shutil
import tempfile
import unittest

from tests import test_gui, test_seen_469
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

# the listeners each element was given, to be asked for later
INIT = """(() => { const all = window.__listens = new WeakMap(), add = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function (kind, f, o) {
    if (this instanceof Element) { const s = all.get(this) || new Set(); s.add(kind); all.set(this, s); }
    return add.call(this, kind, f, o); }; })()"""

# words that only say something, each with why
ONLY_SAYS = [
    "h1, h2, h3, h4, .sub-head",                      # headings
    ".hint, .muted, .note, small, .sr",               # what a place says of itself
    ".field > span, .field > b, .frow > .fl, .seg-label, .layer-group, th, legend, dt",   # the name of a field or a group
    ".check-why, .as-name, .next-text",               # the assistant's words, its buttons beside them
    "#statusbar, #statusbar *",                       # what is going on now
    ".tl-tcs > span, .tl-top *",                      # "Timeline:", "Source:" before the times, which can be pressed
    ".cs-head > span, .cs-sample *, .cset .pct",      # the state its colours are for, the buttons as they are then, a slider's number
    ".monitor.empty .tc-amber",                       # no title open, no time to go to
    ".fw-title > span, .sim-status, .sim-status > b", # a window's name; what the player is doing (its menu and title can be pressed)
    "#flow > svg",                                    # the paper the flowchart is drawn on
]

DEAD = """(says) => {
  const KINDS = ["click", "pointerdown", "mousedown", "dblclick"];
  const NATIVE = "button, input, select, textarea, a[href], summary, [role=button], [role=tab], [role=menuitem], [contenteditable=true], video[controls]";
  const acts = (e) => { if (e.matches(NATIVE)) return true; if (e.matches("label")) return !!e.control;
    const s = window.__listens.get(e); return KINDS.some((k) => s?.has(k) || typeof e["on" + k] === "function"); };
  const out = {};
  for (let y = 3; y < innerHeight; y += 8) for (let x = 3; x < innerWidth; x += 8) {
    const e = document.elementFromPoint(x, y);
    if (!e || e.matches("html, body")) continue;
    let at = e; while (at && !acts(at)) at = at.parentElement;
    if (at) continue;
    const words = [...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim());
    const picture = e.matches("img, canvas, video, svg, svg *");
    if (!(words || picture) || e.matches(says) || (picture && e.closest(".ico, .icon"))) continue;
    const name = (n) => n.tagName.toLowerCase() + (n.id ? "#" + n.id : "") + (typeof n.className === "string" && n.className ? "." + n.className.trim().split(/\\s+/).join(".") : "");
    out[`${name(e.parentElement)} > ${name(e)}`] = [e.textContent.trim().replace(/\\s+/g, " ").slice(0, 60), x, y];
  }
  return out; }"""


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs Playwright and ffmpeg")
class TestNothingDead(unittest.TestCase):
    def test_every_view(self):
        d = tempfile.mkdtemp(prefix="oncemore-grid-")
        self.addCleanup(shutil.rmtree, d, True)
        test_seen_469.make_project(d)
        server = test_gui.GuiServer(d)
        self.addCleanup(server.close)
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page(viewport={"width": 1500, "height": 1000})
            page.add_init_script(INIT)
            page.goto(f"{server.base}/#token={server.app.token}")
            until(page, "S.project && S.project.titles.length === 3")
            dead = {}
            for js, there in test_seen_469.TestSeen.VIEWS:
                page.evaluate("() => { " + js + " }")
                page.locator(there).first.wait_for(timeout=60000)
                until(page, "![...document.images].some((im) => im.src && !im.complete)")
                found = page.evaluate(DEAD, ", ".join(ONLY_SAYS))
                if found:
                    dead[js] = found
                if os.environ.get("ONCEMORE_GRID_SHOTS"):
                    page.screenshot(path=os.path.join(os.environ["ONCEMORE_GRID_SHOTS"], f"grid-{len(dead)}.png"))
            browser.close()
        self.assertEqual(dead, {}, "seen, and nothing happens when it is pressed:\n" + json.dumps(dead, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
