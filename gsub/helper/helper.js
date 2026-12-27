// Chooses readings of the furigana font by the kana around the kanji, for browsers that cut a line between kanji and kana before the font
// sees it (Chromium). Kanji that need another reading are put in <furi-n> with font-feature-settings: "salt" n, which chooses a reading by
// its number (number_font.py). No character of the text changes, so copying and searching get the same text.
//
//   const helper = createHelper(tableReader(table))              table: made by pairs.py
//   helper.apply(document.body, { family: 'Furigana' });  helper.undo(document.body)

const TAG = 'furi-n'
const SKIP = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEXTAREA', 'INPUT', 'SELECT', 'RUBY', 'CODE', 'PRE', 'SVG', 'MATH', 'IFRAME', 'CANVAS'])

// -> text => [[start, end, number]], the kanji to put in an element. The longest kana behind the run that is in the table counts
function tableReader(table) {
  const RUN = /\p{Script=Han}+/gu, KANA = 4
  return text => {
    const out = []
    for (const { 0: run, index: a } of text.matchAll(RUN)) {
      const m = table[run]
      if (!m) continue
      const b = a + run.length
      const left = (text[a - 1] ?? '') + '|'
      let kana = '', says = m[left] ?? m['']
      while (kana.length < KANA && /[ぁ-ゖ]/.test(text[b + kana.length] ?? '')) {
        kana += text[b + kana.length]
        says = m[left + kana] ?? m[kana] ?? says
      }
      if (!says) continue
      let i = a, n = 0
      for (const c of run) { if (says[n]) out.push([i, i + c.length, says[n]]); i += c.length; n++ }
    }
    return out
  }
}

function createHelper(plan) {
  function* blocks(root, family) {
    let nodes = []
    const flush = () => { const x = nodes; nodes = []; return x }
    function* walk(el) {
      if (SKIP.has(el.nodeName.toUpperCase()) || el.isContentEditable) { if (nodes.length) yield flush(); return }
      const cs = getComputedStyle(el), inline = cs.display.startsWith('inline') && cs.display !== 'inline-block'
      if (cs.display === 'none') return
      if ((!inline || el.nodeName === 'BR') && nodes.length) yield flush()
      const use = !family || cs.fontFamily.includes(family)
      for (const c of [...el.childNodes]) {
        if (c.nodeType === 3) { if (use) nodes.push([c, cs, el.localName === TAG]); else if (nodes.length) yield flush() }
        else if (c.nodeType === 1) yield* walk(c)
      }
      if (!inline && nodes.length) yield flush()
    }
    yield* walk(root)
    if (nodes.length) yield flush()
  }

  function apply(root, { family } = {}) {
    const t0 = performance.now()
    let chars = 0, marked = 0
    for (const nodes of blocks(root, family)) {
      const text = nodes.map(([n]) => n.data).join('')
      chars += text.length
      const todo = plan(text)
      if (!todo.length) continue
      let end = text.length
      for (const [node, cs, done] of nodes.reverse()) { // from the back: earlier positions stay right
        const start = end - node.data.length
        while (todo.length && todo.at(-1)[0] >= start) {
          const [a, b, n] = todo.pop()
          if (b > end || done) continue
          if (b < start + node.data.length) node.splitText(b - start)
          const mid = a > start ? node.splitText(a - start) : node
          const el = document.createElement(TAG), rest = cs.fontFeatureSettings
          el.style.fontFeatureSettings = (rest && rest !== 'normal' ? rest + ', ' : '') + `"salt" ${n}`
          mid.replaceWith(el)
          el.append(mid)
          marked++
        }
        end = start
      }
    }
    return { chars, marked, ms: performance.now() - t0 }
  }

  function undo(root) {
    const parents = new Set()
    for (const el of root.querySelectorAll(TAG)) { parents.add(el.parentNode); el.replaceWith(...el.childNodes) }
    for (const p of parents) p.normalize()
  }
  return { apply, undo }
}
