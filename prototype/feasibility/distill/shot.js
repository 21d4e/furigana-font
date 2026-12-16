const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1000, height: 640 }, deviceScaleFactor: 2 });
  await p.goto('file://' + __dirname + '/distilled.html'); await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: __dirname + '/distilled.png' }); await b.close(); })();
