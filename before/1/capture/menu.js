// Captures the menu editor with the main menu open. Usage: node menu.js <url> <outdir>
const { chromium } = require('playwright');
(async () => {
  const [url, out] = process.argv.slice(2);
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 2, locale: 'en-US', colorScheme: 'dark' });
  const p = await ctx.newPage();
  await p.goto(url); await p.waitForTimeout(3500);
  const hide = () => p.evaluate(() => { for (const el of document.querySelectorAll('*')) { if (el.children.length === 0 && /\/tmp\//.test(el.textContent)) el.style.visibility = 'hidden'; } });
  await p.locator('text="×" >> visible=true').first().click().catch(()=>{});
  await p.locator('text="3 buttons" >> visible=true').first().dblclick();
  await p.waitForTimeout(3000);
  await hide(); await p.screenshot({ path: `${out}/menu.png` });
  // select the PLAY ALL button in the layers panel
  await p.locator('text="PLAY ALL" >> visible=true').last().click().catch(e=>console.log(e.message));
  await p.waitForTimeout(1500);
  await hide(); await p.screenshot({ path: `${out}/menu_sel.png` });
  await b.close();
})();
