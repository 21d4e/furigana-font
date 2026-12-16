const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1500, height: 200 } });
  await p.goto('file://' + __dirname + '/toy.html'); await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: __dirname + '/toy.png' }); await b.close(); })();
