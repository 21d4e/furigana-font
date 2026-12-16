const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1100, height: 900 }, deviceScaleFactor: 2 });
  await p.goto('file://' + __dirname + '/compare.html');
  await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: __dirname + '/compare.png', fullPage: true });
  await b.close();
})();
