// What do the marks (variation selectors) do to a page besides choosing readings?  usage: node marks_harm.js marks.ttf base.ttf pairs.json  (pairs: [plain, marked])
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path'); const { execFileSync } = require('child_process');
const [F, B, P] = process.argv.slice(2).map(p => path.resolve(p)); const pairs = JSON.parse(fs.readFileSync(P));
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 900, height: 1000 } }), html = path.join(path.dirname(F), 'harm.html');
  fs.writeFileSync(html, `<!doctype html><html lang=ja><meta charset=utf-8><style>@font-face{font-family:m;src:url(${F})}@font-face{font-family:o;src:url(${B})}body{margin:10px}p{margin:0;font-size:20px;line-height:2}</style><div id=d></div>`);
  await p.goto('file://' + html);
  const out = {};
  // another font, without these sequences: same picture?
  const shot = async (k, fam) => { await p.evaluate(([t, fam]) => { const d = document.getElementById('d'); d.textContent = ''; for (const x of t) { const e = document.createElement('p'); e.style.fontFamily = fam; e.textContent = x; d.append(e); } }, [pairs.slice(0, 20).map(x => x[k]), fam]); await p.evaluate(async f => { await document.fonts.load('20px ' + f, '漢'); }, fam); return p.screenshot(); };
  out['another font draws the marked text like the plain text'] = (await shot(0, 'o')).equals(await shot(1, 'o'));
  Object.assign(out, await p.evaluate(async pairs => {
    await document.fonts.load('20px m', '漢'); const d = document.getElementById('d'), r = {}, vs = /[\u{E0100}-\u{E01EF}]/gu;
    const lines = (t, css) => { d.textContent = ''; const e = document.createElement('p'); e.style.cssText = 'font-family:m;width:415px;' + css; e.textContent = t; d.append(e); const g = document.createRange(), s = []; let top = null, at = 0, i = 0; for (const c of t.match(/.[\u{E0100}-\u{E01EF}]?/gsu)) { g.setStart(e.firstChild, at); at += c.length; g.setEnd(e.firstChild, at); const q = g.getBoundingClientRect(); if (top === null || q.top > top + 15) { s.push(i); top = q.top; } i++; } return s.join(); };
    for (const [n, css] of [['same line breaks', ''], ['same line breaks, auto-phrase', 'word-break:auto-phrase']]) r[n] = pairs.filter(([a, b]) => lines(a, css) === lines(b, css)).length + '/' + pairs.length;
    let find = 0, tried = 0; for (const [a, b] of pairs) { const m = a.match(/[一-鿿]{2,}/); if (!m || !vs.test(b)) continue; vs.lastIndex = 0; const i = [...a].join('').indexOf(m[0]); const cs = b.match(/.[\u{E0100}-\u{E01EF}]?/gsu).slice(i, i + m[0].length).join(''); if (cs === m[0]) continue; d.textContent = b; getSelection().removeAllRanges(); tried++; if (window.find(m[0])) find++; }
    r['find a plain word whose text is marked (window.find)'] = find + '/' + tried;
    r['JavaScript includes() finds it'] = pairs.some(([a, b]) => a !== b) && pairs.filter(([a, b]) => a !== b && b.includes(a)).length + ' of ' + pairs.filter(([a, b]) => a !== b).length;
    d.textContent = pairs.find(([a, b]) => a !== b)[1]; getSelection().selectAllChildren(d); r['copied text keeps the marks'] = vs.test(getSelection().toString()); vs.lastIndex = 0;
    r['NFKC removes the marks'] = !vs.test(d.textContent.normalize('NFKC')); vs.lastIndex = 0;
    d.innerHTML = '<textarea id=t style="font:20px m;width:600px;height:100px"></textarea>'; return r;
  }, pairs));
  await p.evaluate(() => { const t = document.getElementById('t'); t.value = '山\u{E01EF}川'; t.focus(); t.setSelectionRange(0, 0); });
  await p.keyboard.press('ArrowRight'); out['arrow key steps over kanji and mark together'] = await p.evaluate(() => document.getElementById('t').selectionStart) === 3;
  await p.keyboard.press('Backspace'); out['Backspace after a marked kanji leaves'] = await p.evaluate(() => JSON.stringify(document.getElementById('t').value));
  await p.evaluate(([t]) => { const d = document.getElementById('d'); d.textContent = ''; for (const x of t) { const e = document.createElement('p'); e.style.fontFamily = 'm'; e.textContent = x; d.append(e); } }, [pairs.slice(0, 100).map(x => x[1])]);
  await p.pdf({ path: F + '.pdf' }); const txt = execFileSync('pdftotext', ['-raw', F + '.pdf', '-']).toString().replace(/\s/g, '');
  out['PDF text: plain line found'] = pairs.slice(0, 100).filter(([a]) => txt.includes(a)).length + '/100'; out['PDF text: found once marks are dropped'] = pairs.slice(0, 100).filter(([a]) => txt.replace(/[\u{E0100}-\u{E01EF}]/gu, '').includes(a)).length + '/100';
  console.log('Chromium', b.version()); for (const [k, v] of Object.entries(out)) console.log(' ', k + ':', v);
  await b.close(); fs.unlinkSync(html); fs.unlinkSync(F + '.pdf');
})();
