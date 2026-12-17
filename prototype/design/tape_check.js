// Chromium vs HarfBuzz: the width of each test string must equal the sum of advances HarfBuzz gave (readings change the width).
const { chromium } = require('playwright'); const fs = require('fs');
const exp = JSON.parse(fs.readFileSync(__dirname + '/../build/tape.ttf.expect.json'));
(async () => { const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1500, height: 700 }, deviceScaleFactor: 2 });
  fs.writeFileSync(__dirname + '/../build/tape.html', `<meta charset=utf-8><style>@font-face{font-family:tape;src:url(tape.ttf)}
    body{margin:24px;background:#fff;color:#111} p{font:64px/1.9 tape;margin:0;white-space:pre} span{font:100px tape;white-space:pre;position:absolute;left:0;top:2000px}
    .off{font-feature-settings:"rclt" 0}</style>`
    + exp.slice(0, 6).map(e => `<p>${e[0]}</p>`).join('') + `<p class=off>12345本 （規則を切った表示）</p>` + exp.map(e => `<span>${e[0]}</span>`).join(''));
  await p.goto('file://' + __dirname + '/../build/tape.html'); await p.evaluate(() => document.fonts.ready);
  const w = await p.evaluate(() => [...document.querySelectorAll('span')].map(s => s.getBoundingClientRect().width));
  const bad = exp.filter((e, i) => Math.abs(w[i] - e[1] / 10) > 0.05);
  console.log(`Chromium width == HarfBuzz advance: ${exp.length - bad.length}/${exp.length}`, bad.slice(0, 3));
  await p.screenshot({ path: __dirname + '/tape-chromium.png' }); await b.close(); })();
