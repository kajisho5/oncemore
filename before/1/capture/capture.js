// Captures real oncemore GUI states for the teaser. Usage: node capture.js <url> <outdir>
const { chromium } = require('playwright');
(async () => {
  const [url, out] = process.argv.slice(2);
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 2, locale: 'en-US', colorScheme: 'dark' });
  const p = await ctx.newPage();
  await p.goto(url); await p.waitForTimeout(3500);
  // close any dialog (update question) without answering it
  for (const name of ["Don't check"]) { const x = p.getByRole('button', { name }); if (await x.count()) { await x.first().click().catch(()=>{}); } }
  await p.keyboard.press('Escape');
  // hide the local path in the status bar
  await p.evaluate(() => { for (const el of document.querySelectorAll('*')) { if (el.children.length === 0 && /\/tmp\//.test(el.textContent)) el.style.visibility = 'hidden'; } });
  const shot = async (n) => { await p.waitForTimeout(1200); await p.evaluate(() => { for (const el of document.querySelectorAll('*')) { if (el.children.length === 0 && /\/tmp\//.test(el.textContent)) el.style.visibility = 'hidden'; } }); await p.screenshot({ path: `${out}/${n}.png` }); console.log('shot', n); };
  // dismiss the hint row
  await p.locator('text="×" >> visible=true').first().click().catch(()=>{});
  await p.locator('text="main" >> visible=true').first().dblclick().catch(e=>console.log('dbl', e.message));
  await p.waitForTimeout(2500);
  await shot('menu');
  await p.locator('text="Flowchart" >> visible=true').first().click();
  await shot('flow');
  await p.getByText('Chapters (Recital — Main Program)').first().dblclick().catch(e=>console.log(e.message));
  await p.waitForTimeout(12000);
  await shot('chapters');
  await p.getByText('Recital — Main Program', { exact: true }).first().dblclick().catch(e=>console.log(e.message));
  await shot('title');
  await p.locator('text="Build" >> visible=true').first().click().catch(e=>console.log(e.message));
  await shot('build');
  await b.close();
})();
