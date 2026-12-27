// Does the helper make Chromium show what the font reads when it sees the whole line?
// usage: node check.js DIR HARFBUZZJS tests.json num.ttf [pairs.json]     (DIR from reader_font.py, tests.json from ../safari_page.py)
const { chromium } = require('playwright'), http = require('http'), fs = require('fs'), path = require('path')
const [dir, hbdir, testsFile, num, pairs] = process.argv.slice(2)
const names = JSON.parse(fs.readFileSync(num + '.names.json')).names, number = JSON.parse(fs.readFileSync(num + '.numbers.json'))
const read = {} // kanji -> reading -> number
for (const [g, n] of Object.entries(number)) {
  const c = String.fromCodePoint(parseInt(g.slice(1), 16)), r = names[g]
  if (!(read[c] ??= {})[r]) read[c][r] = n
}
const T = JSON.parse(fs.readFileSync(testsFile))
const files = { '/helper.js': [__dirname + '/furigana-helper.js', 'text/javascript'], '/probe.woff2': [dir + '/probe.woff2', 'font/woff2'], '/reader.ttf.gz': [dir + '/reader.ttf.gz', 'application/octet-stream'] }
const html = `<!doctype html><meta charset=utf-8><style>@font-face{font-family:Probe;src:url(/probe.woff2)}
body{font:1000px Probe,sans-serif;margin:0;width:max-content}p{margin:0;white-space:nowrap}.w p{white-space:normal;width:20500px}</style><body>`
const srv = http.createServer((q, r) => {
  if (q.url === '/') return r.writeHead(200, { 'content-type': 'text/html' }).end(html)
  const [f, t] = files[q.url] ?? [path.join(hbdir, 'dist', path.basename(q.url)), q.url.endsWith('.wasm') ? 'application/wasm' : 'text/javascript']
  if (!fs.existsSync(f)) return r.writeHead(404).end()
  r.writeHead(200, { 'content-type': t }).end(fs.readFileSync(f))
}).listen(0, async () => {
  const b = await chromium.launch(), p = await b.newPage()
  p.on('pageerror', e => console.log('error', e.message)); p.on('console', m => m.type() === 'error' && console.log('console', m.text()))
  await p.goto(`http://localhost:${srv.address().port}/`)
  const R = await p.evaluate(async ({ tests, paras, table }) => {
    const out = {}
    await document.fonts.load('10px Probe', '漢')
    let t = performance.now()
    const hb = await import('/index.mjs'), { createHelper, fontReader, tableReader } = await import('/helper.js')
    const font = await new Response((await fetch('/reader.ttf.gz')).body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()
    out.load = performance.now() - t
    const exact = fontReader({ hb, font })
    t = performance.now(); exact.numbers('最初の一文'); out.first = performance.now() - t
    const widths = el => { // advance of every character, by its place in the text of the element
      const w = [], k = document.createTreeWalker(el, 4), r = document.createRange()
      for (let n; (n = k.nextNode());) for (let i = 0; i < n.data.length; i++) { r.setStart(n, i); r.setEnd(n, i + 1); w.push(Math.round([...r.getClientRects()].reduce((a, x) => a + x.width, 0))) }
      return w
    }
    const put = (list, cls) => { const d = document.createElement('div'); d.className = cls; for (const x of list) { const e = document.createElement('p'); e.textContent = x; d.append(e) } document.body.append(d); return d }
    const copied = d => { getSelection().selectAllChildren(d); const s = getSelection().toString(); getSelection().removeAllRanges(); return s }
    for (const [key, list, opt] of [['line', tests, {}], ['wrap', paras, {}], ['wrapBreaks', paras, { breaks: true }], ...(table ? [['tableLine', tests, {}], ['tableWrap', paras, {}]] : [])]) {
      const helper = createHelper(key.startsWith('table') ? tableReader(table) : exact), wide = list === paras
      const d = put(list, wide ? 'w' : ''), o = (out[key] = {})
      o.before = [...d.children].map(widths)
      const text = d.textContent, sel = copied(d)
      Object.assign(o, helper.apply(d, { family: 'Probe', ...opt }))
      o.after = [...d.children].map(widths)
      o.sameText = d.textContent === text
      o.sameCopy = copied(d) === sel
      o.han = [...text].filter(c => /\p{Script=Han}/u.test(c)).length
      const again = helper.apply(d, { family: 'Probe', ...opt }); o.again = again.marked
      helper.undo(d)
      o.undone = JSON.stringify([...d.children].map(widths)) === JSON.stringify(o.before) && !d.querySelector('furi-n')
      o.whole = list.map(x => [...exact.numbers(x)])
      d.remove()
    }
    return out
  }, { tests: T.tests.map(x => x.t + T.end), paras: T.paras.map(x => x + T.end), table: pairs && JSON.parse(fs.readFileSync(pairs)) })
  console.log(`load ${R.load.toFixed(0)} ms, first shaping ${R.first.toFixed(0)} ms`)
  for (const key of Object.keys(R).filter(k => R[k].whole)) {
    const o = R[key]; let n = 0, was = 0, is = 0, none = 0, other = []
    o.whole.forEach((w, i) => w.forEach((x, j) => {
      const text = (/line/i.test(key) ? T.tests[i].t : T.paras[i]) + T.end
      if (!/\p{Script=Han}/u.test(text[j])) return
      if (!x) { none++; return }
      n++; was += o.before[i][j] === 1000 + x; is += o.after[i][j] === 1000 + x
      if (o.after[i][j] !== 1000 + x) other.push([text.slice(Math.max(0, j - 3), j + 4), x, o.after[i][j] - 1000])
    }))
    console.log(key, `${n} kanji (${none} without a number): as the whole line before ${was}, after ${is}; ${o.marked} marked of ${o.han}, ${o.chars} characters in ${o.ms.toFixed(0)} ms;`,
      'text same', o.sameText, 'copy same', o.sameCopy, 'second time marks', o.again, 'undo', o.undone, JSON.stringify(other.slice(0, 6)))
  }
  // against the readings HarfBuzz gave for the font itself, and Mecari's
  let n = 0, eq = 0; const score = { chromium: [0, 0], helped: [0, 0], table: [0, 0] }
  T.tests.forEach((d, i) => [...d.t].forEach((c, j) => {
    if (d.w[j] == null) return
    n++; const want = read[c]?.[d.w[j]] ?? 0
    eq += R.line.whole[i][j] === want
    const good = read[c]?.[d.l[j]]
    for (const [k, w] of [['chromium', R.line.before], ['helped', R.line.after], ...(pairs ? [['table', R.tableLine.after]] : [])]) {
      const x = w[i][j] - 1000
      if (x === 1 && d.l[j] !== '~') { if (!/^[~?]$/.test(d.w[j]) || d.w[j] === '?') score[k][1]++ } else if (x !== good) score[k][0]++
    }
  }))
  console.log(`numbers in the page = the font's own whole-line readings: ${eq} of ${n}; wrong / bare against Mecari:`, JSON.stringify(score))
  await b.close(); srv.close()
})
