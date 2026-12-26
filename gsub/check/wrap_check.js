// Used by wrap_check.py and marks.py (a character and its variation selector count as one): the advance of every character (font units) and where each line starts, for several widths.
const { chromium } = require('playwright'); const fs = require('fs'); const [F, T] = process.argv.slice(2);
(async () => {
  const b = await chromium.launch(), p = await b.newPage(), html = F + '.html';
  fs.writeFileSync(html, `<!doctype html><html lang=ja><meta charset=utf-8><style>@font-face{font-family:f;src:url(${F})}p{margin:0;font:100px/2 f;text-spacing-trim:space-all}</style><p id=p></p>`);
  await p.goto('file://' + html);
  const out = await p.evaluate(async texts => {
    await document.fonts.load('100px f'); const e = document.getElementById('p'), g = document.createRange(), out = {};
    const modes = { 'one line': 'white-space:nowrap' };
    for (const n of [10, 20, 40]) modes[n + ' em'] = `width:${n * 100 + 50}px`;
    modes['20 em, word-break: auto-phrase'] = 'width:2050px;word-break:auto-phrase';
    for (const [m, css] of Object.entries(modes)) {
      e.style.cssText = css; out[m] = { w: [], starts: [] };
      for (const t of texts) {
        e.textContent = t; const w = [], s = []; let top = null;
        let at = 0; const cs = t.match(/.[\u{E0100}-\u{E01EF}]?/gsu); for (let i = 0; i < cs.length; i++) { g.setStart(e.firstChild, at); at += cs[i].length; g.setEnd(e.firstChild, at); const r = g.getBoundingClientRect(); w.push(Math.round(r.width * 10)); if (top === null || r.top > top + 50) { s.push(i); top = r.top; } }
        out[m].w.push(w); out[m].starts.push(s);
      }
    }
    return out;
  }, JSON.parse(fs.readFileSync(T)));
  console.log(JSON.stringify({ version: b.version(), ...out })); await b.close(); fs.unlinkSync(html);
})();
