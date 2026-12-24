// Label text with the public Mecari demo (runs in this Chromium, offline after load).
// usage: node teacher.js sentences.txt out.jsonl [chars]   -> one line per sentence: {"t": text, "s": [[base, reading, w], ...]}
// chars: how much text the demo reads at once (default 6000; 0: one sentence, so that none changes the next one's reading)
// w = 1 when the piece starts a word of the teacher (one <ruby> element of the demo is one word)
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.goto('https://google.github.io/mecari/', { waitUntil: 'load', timeout: 120000 });
  await p.waitForFunction(() => document.querySelectorAll('#ruby-output ruby').length > 0, null, { timeout: 180000 });
  const analyze = text => p.evaluate(async text => {
    const out = document.querySelector('#ruby-output');
    const ta = document.querySelector('#input-form-text');
    const segs = () => {
      const r = [];
      const walk = n => {
        if (n.nodeType === 3) { r.push([n.textContent, '', 1]); return; }
        if (n.tagName === 'RUBY') {
          let base = '', w = 1;
          for (const c of n.childNodes) {
            if (c.nodeType === 3) base += c.textContent;
            else if (c.tagName === 'RT') { r.push([base, c.textContent, w]); base = ''; w = 0; }
            else if (c.tagName !== 'RP') base += c.textContent;
          }
          if (base) r.push([base, '', w]);
          return;
        }
        if (n.tagName === 'BR') { r.push(['\n', '', 1]); return; }
        for (const c of n.childNodes) walk(c);
      };
      for (const c of out.childNodes) walk(c);
      return r;
    };
    ta.value = text; ta.dispatchEvent(new Event('input', { bubbles: true }));
    [...document.querySelectorAll('#input-form button')].find(x => x.textContent.trim() === 'Analyze').click();
    const want = text.replace(/\s/g, '');
    for (let i = 0; i < 600; i++) {
      await new Promise(r => setTimeout(r, 50));
      const s = segs();
      if (s.map(x => x[0]).join('').replace(/\s/g, '') === want) return s;
    }
    return null;
  }, text);
  const lines = fs.readFileSync(process.argv[2], 'utf8').split('\n').filter(Boolean);
  const out = fs.createWriteStream(process.argv[3]);
  let batch = [], size = 0, done = 0, failed = 0;
  const flush = async () => {
    if (!batch.length) return;
    const segs = await analyze(batch.join('\n'));
    if (!segs) { failed += batch.length; batch = []; size = 0; return; }
    // split the segment stream back into sentences by consuming characters
    let k = 0, off = 0;
    for (const line of batch) {
      const mine = []; let need = line.replace(/\s/g, '').length;
      while (need > 0 && k < segs.length) {
        const base = segs[k][0].replace(/\s/g, '');
        if (!base) { k++; off = 0; continue; }
        if (off === 0 && base.length <= need) { mine.push([base, segs[k][1], segs[k][2]]); need -= base.length; k++; }
        else { need = -1; break; } // a segment straddles two sentences: drop the batch tail
      }
      if (need === 0) { out.write(JSON.stringify({ t: line, s: mine }) + '\n'); done++; } else { failed++; }
      if (need < 0) break;
    }
    batch = []; size = 0;
    if (done && done % 5000 < (process.argv[4] === '0' ? 1 : 300)) console.error(`done=${done} failed=${failed}`);
  };
  for (const line of lines) {
    if (/\s/.test(line)) continue;
    batch.push(line); size += line.length;
    if (size > +(process.argv[4] || 6000)) await flush();
  }
  await flush();
  out.end();
  console.error(`done=${done} failed=${failed}`);
  await b.close();
})().catch(e => { console.error('ERR', e.message.slice(0, 400)); process.exit(1); });
