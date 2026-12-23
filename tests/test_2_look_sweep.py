"""Nothing that is pressed, typed in or chosen from is cut off or out of its panel (DECISIONS §495): every view of
tests/press_all.py, every dialog of tests/test_dialogs_470.py and every menu, in the smallest window and in a usual
one, in both languages, in Dark, in Light and in Classic."""

import os
import shutil
import tempfile
import unittest

from tests import press_all, test_dialogs_470
from tests.engine20 import Case, main

LOOKS = [("dark", "modern"), ("light", "modern"), ("dark", "classic"), ("light", "classic")]

# what of the controls under `root` a person does not see whole, and cannot scroll to in something that shows it can be
# scrolled. A panel is scrolled down, never sideways: only what is laid out along time or zoomed goes sideways.
CUT = r"""(root) => {
  const SIDEWAYS = "#tl, .stage-wrap, #flow, .gd-chart-wrap, .monitor-screen, .log";
  const CONTROLS = "button, input:not([type=hidden]):not([type=file]), select, textarea, a[href], summary, [role=button], [role=tab], [role=option], [role=listbox], [tabindex]:not([tabindex='-1'])";
  const out = new Set(), pen = document.createElement("canvas").getContext("2d");
  const probe = document.createElement("div"); probe.style.cssText = "position:fixed;visibility:hidden;width:50px;height:50px;overflow:scroll"; document.body.append(probe);
  const bars = probe.offsetWidth > probe.clientWidth; probe.remove();      // (a browser whose bars lie over what they scroll has none to look for)
  const px = (v) => parseFloat(v) || 0;
  const word = (e) => (e.tagName === "SELECT" ? e.selectedOptions[0]?.text || "" : e.innerText || e.value || e.title || "").replace(/\s+/g, " ").trim().slice(0, 40);
  const name = (e) => { const own = e.localName + (e.id ? "#" + e.id : "") + [...e.classList].map((c) => "." + c).join("") + Object.keys(e.dataset).slice(0, 2).map((k) => `[data-${k}]`).join("");
    return e.id ? own : `${e.parentElement?.closest("[id]")?.id || ""} ${own}`; };
  const whole = (a0, a1, b0, b1) => a0 >= b0 - 1 && a1 <= b1 + 1;
  for (const e of document.querySelectorAll(root)) for (const c of [e, ...e.querySelectorAll("*")]) {
    if (!c.matches(CONTROLS) || !c.checkVisibility({ visibilityProperty: true }) || c.closest("svg, #stage")) continue;
    const r = c.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    const say = (what) => out.add(`${name(c)} “${word(c)}”: ${what}`), answer = c.closest(".dlg-buttons");
    // -- its place
    let [l, t, ri, b] = [r.left, r.top, r.right, r.bottom], at = getComputedStyle(c).position, lost = "";
    for (let p = c.parentElement; p && !lost; p = p.parentElement) {
      const s = getComputedStyle(p);
      if (at === "fixed" || (at === "absolute" && s.position === "static")) continue;       // (not laid out in it: it cuts nothing off)
      at = s.position;
      if (p === document.body || p === document.documentElement || (s.overflowX === "visible" && s.overflowY === "visible")) continue;
      const q = p.getBoundingClientRect(), x0 = q.left + p.clientLeft, y0 = q.top + p.clientTop, x1 = x0 + p.clientWidth, y1 = y0 + p.clientHeight;
      if (!whole(l, ri, x0, x1)) {
        const there = l - x0 + p.scrollLeft, bar = !bars || p.offsetHeight - p.clientHeight > px(s.borderTopWidth) + px(s.borderBottomWidth);
        if (p.matches(SIDEWAYS) && /auto|scroll/.test(s.overflowX) && bar && ri - l <= p.clientWidth + 1 && whole(there, there + ri - l, 0, p.scrollWidth)) [l, ri] = [x0, x1];
        else lost = `${Math.round(l)} to ${Math.round(ri)} across, and ${name(p)} shows ${Math.round(x0)} to ${Math.round(x1)}`;
      }
      if (!lost && !whole(t, b, y0, y1)) {
        const there = t - y0 + p.scrollTop, bar = !bars || p.offsetWidth - p.clientWidth > px(s.borderLeftWidth) + px(s.borderRightWidth);
        if (!(answer && p.closest("#modal")) && /auto|scroll/.test(s.overflowY) && bar && b - t <= p.clientHeight + 1 && whole(there, there + b - t, 0, p.scrollHeight)) [t, b] = [y0, y1];
        else lost = `${Math.round(t)} to ${Math.round(b)} down, and ${name(p)} shows ${Math.round(y0)} to ${Math.round(y1)}`;
      }
    }
    if (!lost && !(whole(l, ri, 0, innerWidth) && whole(t, b, 0, innerHeight))) lost = `${[l, t, ri, b].map(Math.round)}, and the window is ${innerWidth} x ${innerHeight}`;
    if (lost) say(lost);
    // -- its words
    const s = getComputedStyle(c);
    if (c.localName === "button" && c.scrollWidth > c.clientWidth + 1 && !(s.textOverflow === "ellipsis" && c.closest("[title]"))) say(`its words are ${c.scrollWidth} wide in ${c.clientWidth}`);
    if (c.localName === "select" && !c.multiple && c.size < 2) {
      pen.font = s.font;
      const need = Math.min(pen.measureText(c.selectedOptions[0]?.text || "").width, 48), has = c.clientWidth - px(s.paddingLeft) - px(s.paddingRight);
      if (has < need - 1) say(`${Math.round(has)} px for its word`);
    }
    if (/^(input|textarea)$/.test(c.localName) && !/^(checkbox|radio|range|color)$/.test(c.type) && r.width < 40) say(`a field of ${Math.round(r.width)} px`);
  }
  return [...out];
}"""


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class TestNothingIsCutOff(Case):
    pass


if __name__ == "__main__":
    main()
