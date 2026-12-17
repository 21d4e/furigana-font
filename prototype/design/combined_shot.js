// Chromium: screenshot of sample lines, and layout time of 3,000 sentences with the rules on and off.
const { chromium } = require('playwright'); const fs = require('fs');
const font = process.argv[2] || 'combined-st.ttf';
const lines = JSON.parse(fs.readFileSync(__dirname + '/../build/lines.json'));
const samples = ['相内駅で降りた。愛子駅と厚岸駅に着いた。', '12345本の木と、3人の学生。', '山3本、川1本。今日は2026年です。', '東京の大人は一人で上手に生きる。', '手を上げる。山に上る。下りる。'];
(async () => { const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1300, height: 720 }, deviceScaleFactor: 2 });
  fs.writeFileSync(__dirname + '/../build/combined.html', `<meta charset=utf-8><style>@font-face{font-family:f;src:url(${font})}
    body{margin:24px;background:#fff;color:#111} p{font:52px/2.1 f;margin:0;white-space:pre} #bulk{font:16px/2 f;width:1200px;position:absolute;top:3000px}</style>`
    + samples.map(s => `<p>${s}</p>`).join('') + `<div id=bulk></div>`);
  await p.goto('file://' + __dirname + '/../build/combined.html'); await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: __dirname + '/combined-chromium.png' });
  const t = await p.evaluate((lines) => { const d = document.getElementById('bulk'); const out = { on: [], off: [] };
    for (let k = 0; k < 5; k++) for (const mode of ['off', 'on']) {
      d.textContent = ''; d.style.fontFeatureSettings = mode === 'off' ? '"rclt" 0' : 'normal'; d.offsetHeight;
      const t0 = performance.now(); d.textContent = lines.join('\n') + k; d.offsetHeight; out[mode].push(performance.now() - t0); }
    return out; }, lines);
  const med = a => a.sort((x, y) => x - y)[2].toFixed(0), chars = lines.join('').length;
  console.log(`${font}: layout of ${chars} characters, median of 5: rules on ${med(t.on)} ms, rules off ${med(t.off)} ms`);
  await b.close(); })();
