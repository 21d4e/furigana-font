// Drive the public Mecari demo in Chromium: read the readings it gives and time the analysis.
// usage: node demo_probe.js sentences.txt
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.goto('https://google.github.io/mecari/', { waitUntil: 'load', timeout: 120000 });
  await p.waitForFunction(() => document.querySelectorAll('#ruby-output ruby').length > 0, null, { timeout: 180000 });
  const analyze = async text => p.evaluate(async text => {
    const out = document.querySelector('#ruby-output');
    const ta = document.querySelector('#input-form-text');
    const render = () => [...out.childNodes].map(n => {
      if (n.nodeType === 3) return n.textContent;
      if (n.tagName !== 'RUBY') return n.textContent;
      let base = ''; for (const c of n.childNodes) if (c.nodeType === 3) base += c.textContent; else if (!['RT', 'RP'].includes(c.tagName)) base += c.textContent;
      return base + '(' + [...n.querySelectorAll('rt')].map(x => x.textContent).join('') + ')';
    }).join('');
    const changed = new Promise(res => { const mo = new MutationObserver(() => { mo.disconnect(); res(); }); mo.observe(out, { childList: true, subtree: true, characterData: true }); });
    ta.value = text; ta.dispatchEvent(new Event('input', { bubbles: true }));
    const t = performance.now();
    [...document.querySelectorAll('#input-form button')].find(x => x.textContent.trim() === 'Analyze').click();
    await Promise.race([changed, new Promise(r => setTimeout(r, 15000))]);
    const ms = performance.now() - t;
    await new Promise(r => setTimeout(r, 200));
    return { ms, text: render() };
  }, text);
  const lines = fs.readFileSync(process.argv[2], 'utf8').split('\n').filter(Boolean);
  for (const line of lines) console.log((await analyze(line)).text);
  // timing: analysis + rendering of N copies of the sample text, measured in the page
  const all = lines.join('');
  for (const k of [1, 4, 16, 64]) {
    await analyze('あ');
    const r = await analyze(all.repeat(k));
    console.error(`chars=${all.length * k} analyze+render=${r.ms.toFixed(1)}ms (${(r.ms / (all.length * k) * 1000).toFixed(1)} us/char)`);
  }
  await b.close();
})().catch(e => { console.error('ERR', e.message.slice(0, 400)); process.exit(1); });
