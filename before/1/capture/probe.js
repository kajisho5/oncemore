const { chromium } = require('playwright');
(async () => {
  const url = process.argv[2], out = process.argv[3];
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 2, locale: 'en-US' });
  const p = await ctx.newPage();
  await p.goto(url); await p.waitForTimeout(4000);
  await p.screenshot({ path: out });
  const txt = await p.evaluate(() => [...document.querySelectorAll('[role=tab], .tab, button')].slice(0,80).map(e => e.textContent.trim()).filter(Boolean).join(' | '));
  console.log(txt);
  await b.close();
})();
