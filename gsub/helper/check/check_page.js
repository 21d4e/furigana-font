// The bookmarklet and the userscript in Chromium: text, copied text and width stay the same, later text is helped too, a second click undoes all.
// usage: node check_page.js build/helper SHOTS [url ...]        (the font must be installed; needs Playwright. SHOTS: a folder for screenshots)
const { chromium } = require('playwright'), http = require('http'), fs = require('fs')
const [pack, shots, ...urls] = process.argv.slice(2)
const user = fs.readFileSync(pack + '/furigana.user.js', 'utf8'), mark = fs.readFileSync(pack + '/使い方.html', 'utf8').match(/href="(javascript:[^"]*)"/)[1].replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#x27;/g, "'").replace(/&amp;/g, '&')
fs.mkdirSync(shots, { recursive: true })
const page = `<!doctype html><html lang=ja><meta charset=utf-8><meta name=viewport content="width=device-width"><title>見本</title>
<style>body{font:20px/1.5 "Noto Serif CJK JP",serif;max-width:40em;margin:24px auto;padding:0 16px;color:#222;background:#fff}span{color:#a00}button{font:inherit}</style>
<h1>行った店と行われた祭り</h1>
<p>昨日、友人と祭りに行った。祭りは川の近くで行われ、多くの人が来ていた。まだ来ない人もいたが、先に食べ物を買って食べた。<b>来月</b>も来られるとよい。</p>
<p>階段を下りると、荷物を下ろす人がいた。空いた席に座り、窓を開けた。後で山に登り、その後に温泉へ入った。</p>
<p>強調の<span>途中で行</span>った場合や、<a href=#>細かい字</a>と細い道、苦い薬と苦しい息。日向で遊ぶ。</p>
<p>コード <code>行った</code> と入力欄 <input value="行った"> <textarea>来ない</textarea></p>
<div contenteditable>編集できる所に行った。</div><p id=live></p>`
const csp = "default-src 'none'; style-src 'unsafe-inline'; font-src 'none'"
const srv = http.createServer((q, r) => r.writeHead(200, { 'content-type': 'text/html', ...(q.url === '/csp' ? { 'content-security-policy': csp } : {}) }).end(page)).listen(0, async () => {
  const base = `http://localhost:${srv.address().port}`, b = await chromium.launch()
  const state = () => {
    getSelection().selectAllChildren(document.body); const copy = getSelection().toString(); getSelection().removeAllRanges()
    return { text: document.body.textContent, copy, wide: document.documentElement.scrollWidth, marks: [...document.querySelectorAll('furi-n')].map(e => e.textContent + e.style.fontFeatureSettings.match(/\d+/)[0]).join(' '), last: window.__furiganaPage?.last }
  }
  for (const [name, url, how] of [['bookmarklet', base + '/', 'mark'], ['userscript', base + '/', 'user'], ['userscript-csp', base + '/csp', 'user'], ...urls.map((u, i) => ['site' + i, u, 'user'])]) {
    const p = await b.newPage({ viewport: { width: 900, height: 900 }, deviceScaleFactor: 2 }), errors = []
    p.on('pageerror', e => errors.push(e.message))
    try { await p.goto(url, { waitUntil: 'load', timeout: 25000 }) } catch (e) { console.log(name, url, 'not opened:', e.message.split('\n')[0]); continue }
    const before = await p.evaluate(state)
    const cdp = await p.context().newCDPSession(p)
    // a bookmark is clicked by the user: the page's CSP does not count; Runtime.evaluate and location = javascript: stand for the two
    if (how === 'mark') await p.evaluate(u => { location.href = u }, mark); else await cdp.send('Runtime.evaluate', { expression: user })
    await p.waitForTimeout(1200)
    const after = await p.evaluate(state)
    const fonts = await (async () => { await cdp.send('DOM.enable'); await cdp.send('CSS.enable'); const { root } = await cdp.send('DOM.getDocument', { depth: 0 }); const { nodeId } = await cdp.send('DOM.querySelector', { nodeId: root.nodeId, selector: 'p[data-furigana],[data-furigana]' }); return nodeId ? (await cdp.send('CSS.getPlatformFontsForNode', { nodeId })).fonts.map(f => f.familyName + ' ' + f.glyphCount) : [] })()
    console.log(`\n${name} ${url.replace(base, '')}`, 'text same', after.text === before.text, 'copy same', after.copy === before.copy, 'width', before.wide, '->', after.wide, JSON.stringify(after.last), fonts.join(', '), errors.slice(0, 2).join(' | '))
    console.log(' ', after.marks.slice(0, 500))
    await p.screenshot({ path: `${shots}/${name}.png` })
    if (how === 'mark' || name === 'userscript') {
      await p.evaluate(() => { document.querySelector('#live').textContent = 'あとから足した文でも行った、行われた。' }); await p.waitForTimeout(500)
      console.log('  added later:', (await p.evaluate(state)).marks.split(' ').slice(-2).join(' '))
    }
    if (how === 'mark') { await p.evaluate(u => { location.href = u }, mark); await p.waitForTimeout(500); const off = await p.evaluate(state); console.log('  second click: marks', off.marks.length, 'left', await p.evaluate(() => document.querySelectorAll('[data-furigana]').length)) }
    await p.close()
  }
  await b.close(); srv.close()
})
