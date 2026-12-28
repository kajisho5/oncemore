"""なぜ Mac の WebKit でプロパティの位置が40ピクセルずれるのか（一時的なブランチだけ）。"""
import json, sys
from tests.test_2_same_place_580 import TestTheSamePlace as T

LOG = """() => { const el = document.querySelector('#inspector'); window.__log = []; const t0 = performance.now();
  const kids = () => { const f = document.querySelector('#inspector #st-tracking'); const top = el.getBoundingClientRect().top; const out = {};
    for (const n of [...el.children, ...el.querySelectorAll('.field, .hint, .cset, .cs-sample, #both-in-one')]) { const r = n.getBoundingClientRect(); const k = (n.id || n.className || n.tagName) + '|' + (n.textContent || '').trim().slice(0, 24); out[k] = Math.round(r.height * 10) / 10; } return out; };
  const d = Object.getOwnPropertyDescriptor(Element.prototype, 'scrollTop');
  Object.defineProperty(el, 'scrollTop', { configurable: true, get() { return d.get.call(this); }, set(v) { const a = d.get.call(this); d.set.call(this, v); window.__log.push([Math.round(performance.now() - t0), 'set', a, v, d.get.call(this), (new Error().stack || '').split('\\n').slice(1, 5).map((x) => x.split('@')[0]).join('<')]); } });
  let last = ''; const tick = () => { const f = document.querySelector('#inspector #st-tracking')?.closest('.field'); if (f) { const y = Math.round(f.getBoundingClientRect().top - el.getBoundingClientRect().top), k = kids(), s = JSON.stringify([y, el.scrollTop, k]);
      if (s !== last) { const was = last ? JSON.parse(last)[2] : {}; window.__log.push([Math.round(performance.now() - t0), 'now', 'y', y, 'top', el.scrollTop, 'high', el.scrollHeight, 'changed', Object.entries(k).filter(([a, b]) => was[a] !== b).slice(0, last ? 40 : 0), Object.keys(was).filter((a) => !(a in k)).slice(0, 20)]); last = s; } } window.__raf = requestAnimationFrame(tick); };
  tick(); }"""

class Why(T):
    def runTest(self):
        with self.page(self.serve(self.two_pages()), "ja-JP") as page:
            self.open(page)
            print("overflow-anchor:", page.evaluate("CSS.supports('overflow-anchor', 'none')"), page.evaluate("navigator.userAgent"))
            self.press(page, ".stage .el.button[data-i='1']")
            self.bring(page, "#st-tracking")
            page.locator("#st-tracking").focus()
            page.evaluate(LOG)
            for i in (2, 0, 1):
                page.evaluate("() => { __log.push(['---']); }")
                self.press(page, f".stage .el.button[data-i='{i}']")
                page.wait_for_timeout(700)
                print("button", i, "y", self.y(page, "#st-tracking"))
            for row in page.evaluate("__log"):
                print(json.dumps(row, ensure_ascii=False)[:1500])

if __name__ == "__main__":
    import unittest
    r = unittest.TextTestRunner(verbosity=2).run(Why())
    sys.exit(not r.wasSuccessful())
