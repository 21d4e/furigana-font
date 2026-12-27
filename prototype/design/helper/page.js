// The part the bookmarklet and the userscript share: sets any page in the furigana font and helps it with okurigana.
// pack.py puts the helper and the table in front of it. The font must be installed (it is taken with local(), which a page's CSP allows).
function furiganaPage({ table, name, auto }) {
  const KEY = '__furiganaPage'
  if (window[KEY]) return window[KEY].toggle()
  const FAMILY = 'FuriganaOnPage', ATTR = 'data-furigana', helper = createHelper(tableReader(table))
  const JA = /[\u3040-\u30ff\u3400-\u9fff]/, stacks = new Map(), sheet = new CSSStyleSheet()
  const face = `@font-face{font-family:${FAMILY};src:local("${name}");unicode-range:U+3000-30FF,U+3400-4DBF,U+4E00-9FFF,U+FF00-FFEF}`
  const whole = /^Apple/.test(navigator.vendor) // Safari hands the font whole lines: it reads better without help
  let on = false, timer = 0
  const todo = new Set()

  const write = () => sheet.replaceSync(face + [...stacks].map(([s, n]) => `[${ATTR}="${n}"]{font-family:${FAMILY},${s}!important}`).join('') + `[${ATTR}-tight]{line-height:normal!important}`)
  function set(root) {
    const before = stacks.size, found = new Set(), walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
    for (let t; (t = walk.nextNode());) {
      const el = t.parentElement
      if (el && el.localName !== 'furi-n' && !el.hasAttribute(ATTR) && !/^(script|style|noscript|textarea|code|pre)$/.test(el.localName) && JA.test(t.data)) found.add(el)
    }
    const jobs = [...found].map(el => { const cs = getComputedStyle(el); return [el, cs.fontFamily, parseFloat(cs.lineHeight) < 1.6 * parseFloat(cs.fontSize)] })
    for (const [el, stack, tight] of jobs) {
      if (/monospace/.test(stack)) continue
      const own = stack.replaceAll(FAMILY + ', ', '')
      if (!stacks.has(own)) stacks.set(own, stacks.size)
      el.setAttribute(ATTR, stacks.get(own))
      if (tight) el.setAttribute(ATTR + '-tight', '')
    }
    if (stacks.size > before || !sheet.cssRules.length) write()
    return whole ? null : helper.apply(root, { family: FAMILY })
  }
  const watch = new MutationObserver(list => {
    for (const m of list) {
      if (m.type === 'characterData') { if (m.target.parentElement) todo.add(m.target.parentElement) }
      else for (const n of m.addedNodes) if (n.nodeType === 1 && n.localName !== 'furi-n') todo.add(n); else if (n.nodeType === 3 && m.target.localName !== 'furi-n') todo.add(m.target)
    }
    if (todo.size) { clearTimeout(timer); timer = setTimeout(flush, 200) }
  })
  const start = () => watch.observe(document.body, { childList: true, subtree: true, characterData: true })
  function flush() {
    watch.disconnect()
    for (const n of [...todo]) if (n.isConnected) set(n)
    todo.clear()
    start()
  }
  function toggle() {
    on = !on
    if (on) {
      document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet]
      api.last = set(document.body)
      start()
    } else {
      watch.disconnect()
      helper.undo(document.body)
      document.adoptedStyleSheets = document.adoptedStyleSheets.filter(s => s !== sheet)
      for (const el of document.querySelectorAll(`[${ATTR}]`)) { el.removeAttribute(ATTR); el.removeAttribute(ATTR + '-tight') }
    }
    return on
  }
  const api = (window[KEY] = { toggle, last: null })
  if (auto || auto === undefined) toggle()
}
