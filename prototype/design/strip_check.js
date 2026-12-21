// Chromium: what the cells left after shaping do to a page, and whether taking them out (STRIP in build_combined.py) changes it.
// usage: node strip_check.js build/lines.json none.ttf lig.ttf null.ttf
// The paragraphs are 410 px, not a whole number of characters: at exactly 25 em a rounding of 1/64 px moves the line break.
// Every measure is compared with the same font with its rules off (rclt 0), whose text has no cells at all.
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path'); const { execFileSync } = require('child_process');
const [L, ...fonts] = process.argv.slice(2).map(p => path.resolve(p));
const all = JSON.parse(fs.readFileSync(L)); const norm = s => s.normalize('NFKC').replace(/\s/g, '');
(async () => {
  const b = await chromium.launch(); const dir = path.dirname(fonts[0]);
  console.log('Chromium', b.version());
  for (const f of fonts) {
    const p = await b.newPage(); const html = path.join(dir, 'strip.html');
    fs.writeFileSync(html, `<meta charset=utf-8><style>@font-face{font-family:f;src:url(${f})}body{margin:20px;font:16px/2.2 f}.off{font-feature-settings:"rclt" 0}
      p{margin:0;width:410px}span{white-space:pre}</style><div id=w></div>`);
    await p.goto('file://' + html);
    const r = await p.evaluate(async (lines) => {
      await document.fonts.load('16px f');
      const w = document.getElementById('w'), res = {};
      const carets = n => { const a = []; const g = document.createRange(); for (let i = 0; i < n.length; i++) { g.setStart(n, i); g.setEnd(n, i + 1); const q = g.getBoundingClientRect(); a.push([q.left, q.right, q.top]); } return a; };
      const put = (t, css, off, tag) => { const e = document.createElement(tag); e.style.cssText = css; if (off) e.className = 'off'; e.textContent = t; w.append(e); return e; };
      // digits with a reading are wider than plain ones, so lines with digits are left out of the comparison with the rules off
      const plain = lines.filter(t => !/[0-9０-９]/.test(t)).slice(0, 400);
      const tests = { caret: ['white-space:pre', 'span'], 'letter-spacing 3px': ['white-space:pre;letter-spacing:3px', 'span'], justify: ['text-align:justify', 'p'], 'justify inter-character': ['text-align:justify;text-justify:inter-character', 'p'] };
      for (const [name, [css, tag]] of Object.entries(tests)) {
        let same = 0, worst = 0;
        for (const t of plain) {
          const text = tag === 'p' ? t + t + t : t;
          const x = put(text, css, false, tag), cx = carets(x.firstChild); w.textContent = '';
          const y = put(text, css, true, tag), cy = carets(y.firstChild); w.textContent = '';
          const d = Math.max(...cx.map((c, i) => Math.max(...c.map((v, k) => Math.abs(v - cy[i][k]))))); worst = Math.max(worst, d); if (d < 0.05) same++;
        }
        res[name] = `${same}/${plain.length} (worst ${worst.toFixed(1)} px)`;
      }
      let hit = 0, n = 0;  // a click on the right half of a character should put the caret after it
      for (const t of plain.slice(0, 100)) { const e = put(t, 'white-space:pre', false, 'span'); carets(e.firstChild).forEach((c, i) => { if (c[1] > innerWidth - 5) return; const q = document.caretRangeFromPoint(c[0] + (c[1] - c[0]) * 0.75, c[2] + 5); n++; if (q && q.startOffset === i + 1) hit++; }); w.textContent = ''; }
      res['click puts the caret right'] = `${hit}/${n}`;
      for (const t of plain.slice(0, 200)) put(t, '', false, 'p');
      const d = put('', 'width:1200px', false, 'div'); const time = [];
      const keep = w.innerHTML; for (let k = 0; k < 7; k++) { d.textContent = ''; d.offsetHeight; const t0 = performance.now(); d.textContent = lines.join('\n') + k; d.offsetHeight; time.push(performance.now() - t0); }
      d.remove(); res['layout ms'] = time.sort((a, b) => a - b)[3].toFixed(0);
      return { res, printed: plain.slice(0, 200) };
    }, all);
    const pdf = path.join(dir, 'strip.pdf'); await p.pdf({ path: pdf });
    const text = norm(execFileSync('pdftotext', ['-raw', pdf, '-'], { maxBuffer: 1 << 28 }).toString());
    r.res['PDF text: lines found whole'] = `${r.printed.filter(t => text.includes(norm(t))).length}/${r.printed.length}`;
    r.res['PDF bytes'] = fs.statSync(pdf).size;
    fs.renameSync(pdf, path.join(dir, path.basename(f, '.ttf') + '.pdf'));
    console.log(path.basename(f)); for (const [k, v] of Object.entries(r.res)) console.log('  ' + k.padEnd(30), v);
    await p.close();
  }
  await b.close();
})();
