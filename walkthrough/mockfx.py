"""「文字のエフェクト」の画面の見本。いまのアプリの画面に、足す欄だけを差し込んで撮る（一時的なブランチだけ。アプリは変えない）。

    python mockfx.py <oncemore-core> <project> <out>
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
CORE, PROJECT, OUT = (os.path.abspath(x) for x in sys.argv[1:4])
os.environ["ONCEMORE_RUST_BIN"] = CORE
from playwright.sync_api import sync_playwright  # noqa: E402
from tests import test_gui  # noqa: E402

os.makedirs(OUT, exist_ok=True)
STAGE = r"""() => {
  const st = document.querySelector('#stage'), k = st.getBoundingClientRect().height / 480;
  const px = (v) => (v * k).toFixed(2) + 'px';
  const glow = (c, s, a = 1) => `0 0 ${px(s)} ${c}, 0 0 ${px(s)} ${c}, 0 0 ${px(s / 3)} ${c}`;
  const el = (kind, i) => st.querySelector(`.el[data-kind="${kind}"][data-i="${i}"]:not(.bare)`);
  for (const i of [0, 1]) { const e = el('text', i); e.style.textShadow = glow('#3FA9FF', 16); }
  const g = el('text', 2);
  g.style.background = 'linear-gradient(#FFF6CF 22%, #E9B949 50%, #B57A1E 58%, #FBE08A 88%)'; g.style.webkitBackgroundClip = 'text'; g.style.backgroundClip = 'text';
  g.style.webkitTextFillColor = 'transparent'; g.style.filter = `drop-shadow(${px(2)} ${px(2)} ${px(3)} #000C)`;
  el('button', 0).style.textShadow = glow('#3FA9FF', 9);
  const a = st.querySelector('.hl-area[data-hl="0"]');
  if (a) a.style.boxShadow = `0 0 ${px(6)} ${px(1)} #3FA9FFCC, inset 0 0 ${px(6)} ${px(1)} #3FA9FFCC`;
}"""
PANEL = r"""(o) => {
  const box = document.querySelector('#st-shadow').closest('.grid2');
  const num = (v, w = 52) => `<input type="number" value="${v}" style="width:${w}px">`;
  const cap = (x) => `<span class="fx-cap">${x}</span>`;
  const row = (name, on, body) => `<label class="field"><span><input type="checkbox" ${on ? 'checked' : ''}> ${name}</span><span class="row fx-row">${body}</span></label>`;
  const css = document.createElement('style');
  css.textContent = `.fx-cap { flex: 0 0 auto; color: var(--label-text); font-size: var(--fs-sm); margin-left: 4px; }
    #inspector .fx-row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; } #inspector .fx-row > * { flex: 0 0 auto; } #inspector .fx-row input[type=number] { max-width: 46px; padding-right: 2px; } #inspector label.field > span:first-child:has(input) { white-space: nowrap; letter-spacing: -.3px; }
    #inspector .fx-row input[type=color] { flex: 0 0 40px; width: 40px; min-width: 0; } #inspector .fx-row input[type=range] { flex: 1 1 80px; min-width: 0; }
    .fx-looks { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 6px; margin: 2px 0 10px; }
    .fx-looks button { display: grid; justify-items: center; gap: 3px; padding: 6px 0 5px; font-size: var(--fs-sm); }
    .fx-looks b { font-size: 19px; line-height: 1.15; font-weight: 700; } .fx-looks .on { outline: 2px solid var(--c-accent); outline-offset: -1px; }`;
  document.head.append(css);
  const look = (n, st, on) => `<button class="small ${on ? 'on' : ''}"><b style="${st}">Aあ</b>${n}</button>`;
  const metal = (c) => `background:linear-gradient(${c});-webkit-background-clip:text;-webkit-text-fill-color:transparent`;
  const h = [...document.querySelectorAll('#inspector h3')].find((x) => x.textContent.trim() === '文字のスタイル');
  h.insertAdjacentHTML('afterend', `<div class="fx-looks">${look('なし', '', o.look === 'none')}${look('ネオン', 'color:#fff;text-shadow:0 0 7px #3FA9FF,0 0 7px #3FA9FF,0 0 2px #3FA9FF', o.look === 'neon')}${
    look('影', 'text-shadow:1px 2px 5px #000,1px 2px 5px #000', false)}${look('金', metal('#FFF6CF 15%,#E9B949 48%,#B57A1E 58%,#FBE08A 90%'), o.look === 'gold')}${look('銀', metal('#FFFFFF 15%,#C9D1DB 48%,#8390A0 58%,#EEF2F7 90%'), false)}</div>`);
  const outline = box.querySelector('#st-outline').closest('label'); outline.querySelector('.row').classList.add('fx-row');
  const sh = box.querySelector('#st-shadow').closest('label'); sh.querySelector('.row').classList.add('fx-row');
  if (o.shadow) { sh.querySelector('#st-shadow').checked = true; sh.querySelector('#st-shadow-o').value = 2; }
  sh.insertAdjacentHTML('afterend', (o.shadow ? `<label class="field"><span>影のぼかし</span><span class="row fx-row">${num(6)}</span></label>` : '') + row('光', o.glow, `<input type="color" value="#3fa9ff">${cap('大きさ')}${num(16)}`)
    + (o.glow ? `<label class="field"><span>光の強さ</span><span class="row fx-row"><input type="range" min="0" max="100" value="100"><span class="mono">100%</span></span></label>` : '')
    + row('グラデーション', o.ramp, `<input type="color" value="#fff6cf">${cap('から')}<input type="color" value="#fbe08a">`));
  h.scrollIntoView({ block: 'start' });
}"""
MENU = r"""() => {
  const f = document.querySelector('#inspector [data-k="highlight_width"]').closest('label');
  f.insertAdjacentHTML('afterend', `<label class="field"><span>ハイライトの光（px）</span><input type="number" style="width:90px" value="8" placeholder="0"><div class="hint">選んだボタンの枠や文字のまわりが、選択中の色で光ります。空欄なら光りません。となりのボタンに届く前で止まります。DVD では、なめらかには消えず、2 段の光になります。</div></label>`);
  f.scrollIntoView({ block: 'center' });
}"""
server = test_gui.GuiServer(PROJECT, CORE)
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 1560, "height": 1000}, locale="ja-JP", device_scale_factor=2)
    page.goto(f"{server.base}/#token={server.app.token}")
    page.wait_for_function("() => typeof S === 'object' && S.project?.menus?.length === 1")

    def fresh(pick):
        page.evaluate("() => { LANG = 'ja'; select('menu', 'menu1'); renderAll(); }")
        page.locator(".stage .thumb-pv img").first.wait_for()
        page.wait_for_timeout(2500)
        page.evaluate(pick)
        page.wait_for_timeout(1800)

    pick = "(() => { S.element = { kind: 'text', i: %d }; S.sels = [S.element]; renderMain(); renderInspector(); })()"
    fresh(pick % 0)
    page.evaluate("() => [...document.querySelectorAll('#inspector h3')].find((x) => x.textContent.trim() === '文字のスタイル').scrollIntoView({ block: 'start' })")
    page.wait_for_timeout(500)
    page.screenshot(path=os.path.join(OUT, "0-now.png"))
    page.evaluate(PANEL, {"look": "neon", "glow": True})
    page.evaluate(STAGE)
    page.wait_for_timeout(700)
    page.screenshot(path=os.path.join(OUT, "1-glow.png"))
    fresh(pick % 2)
    page.evaluate(PANEL, {"look": "gold", "ramp": True, "shadow": True})
    page.evaluate(STAGE)
    page.wait_for_timeout(700)
    page.screenshot(path=os.path.join(OUT, "2-gold.png"))
    fresh("(() => { S.element = null; S.sels = []; renderMain(); renderInspector(); })()")
    page.evaluate(MENU)
    page.evaluate(STAGE)
    page.wait_for_timeout(700)
    page.screenshot(path=os.path.join(OUT, "3-menu.png"))
    browser.close()
server.close()
