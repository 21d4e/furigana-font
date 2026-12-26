// Chromium: do two fonts lay out every line to the same width, and how long does each take? usage: node chromium_ab.js a.ttf b.ttf lines.json
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path');
const [A, B, L] = process.argv.slice(2).map(p => path.resolve(p));
const lines = JSON.parse(fs.readFileSync(L));
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  const html = path.join(path.dirname(A), 'ab.html');
  fs.writeFileSync(html, `<meta charset=utf-8><style>@font-face{font-family:a;src:url(${A})}@font-face{font-family:b;src:url(${B})}
    span{font-size:20px;white-space:pre} div{width:100000px} .bulk{font:16px/2 a;width:1200px}</style><div id=w></div><div class=bulk id=bulk></div>`);
  await p.goto('file://' + html);
  const r = await p.evaluate(async (lines) => {
    await Promise.all([document.fonts.load('20px a'), document.fonts.load('20px b')]);
    const w = document.getElementById('w'); let same = 0; const diff = [];
    for (const t of lines.slice(0, 800)) {
      const sa = document.createElement('span'); sa.style.fontFamily = 'a'; sa.textContent = t;
      const sb = document.createElement('span'); sb.style.fontFamily = 'b'; sb.textContent = t;
      w.append(sa, sb); const x = sa.getBoundingClientRect().width, y = sb.getBoundingClientRect().width; w.textContent = '';
      if (Math.abs(x - y) < 0.01) same++; else if (diff.length < 5) diff.push(t);
    }
    const d = document.getElementById('bulk'); const out = { a: [], b: [], off: [] };
    for (let k = 0; k < 5; k++) for (const mode of ['off', 'a', 'b']) {
      d.textContent = ''; d.style.fontFamily = mode === 'b' ? 'b' : 'a'; d.style.fontFeatureSettings = mode === 'off' ? '"rclt" 0' : 'normal'; d.offsetHeight;
      const t0 = performance.now(); d.textContent = lines.join('\n') + k; d.offsetHeight; out[mode].push(performance.now() - t0);
    }
    return { same, diff, out };
  }, lines);
  const med = a => a.sort((x, y) => x - y)[2].toFixed(0), chars = lines.join('').length;
  console.log(`same width: ${r.same}/800 lines; differing: ${JSON.stringify(r.diff)}`);
  console.log(`layout of ${chars} characters, median of 5: ${path.basename(A)} ${med(r.out.a)} ms, ${path.basename(B)} ${med(r.out.b)} ms, rules off ${med(r.out.off)} ms`);
  await b.close();
})();
