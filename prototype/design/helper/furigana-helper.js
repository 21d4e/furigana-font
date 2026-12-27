// Helps the furigana font in browsers that cut a line between kanji and kana before the font sees it (Chromium, Firefox).
// A reader says which kanji need another reading; they are put in <furi-n> with font-feature-settings: "salt" n, which chooses a reading
// by its number. No character of the text changes, so copying, searching and reading aloud get the same text. Two readers:
//   tableReader(table)        a small table of pairs.py: a run of kanji and the kana behind it -> numbers
//   fontReader({ hb, font })  the font itself, asked with HarfBuzz (WebAssembly) how it reads the whole text: exact, but megabytes
//
//   const helper = createHelper(tableReader(table))
//   helper.apply(document.body, { family: 'Furigana' });  helper.undo(document.body)

const HAN = /[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff々〆ヶ〇]|[\ud840-\ud8bf][\udc00-\udfff]/u
const TAG = 'furi-n'
const SKIP = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEXTAREA', 'INPUT', 'SELECT', 'RUBY', 'CODE', 'PRE', 'SVG', 'MATH', 'IFRAME', 'CANVAS'])

const script = c => /\p{Script=Han}/u.test(c) ? 'han' : /[\p{Script=Hiragana}\p{Script=Katakana}ー]/u.test(c) ? 'kana' : /\p{L}/u.test(c) ? 'latin' : null

// [[start, end]] of the runs the browser makes; characters of no script go with those before them
export function runsOf(text) {
  const out = []
  let at = 0, now = null, i = 0
  for (const c of text) {
    const s = script(c)
    if (s && now && s !== now) { out.push([at, i, now]); at = i }
    if (s) now = s
    i += c.length
  }
  out.push([at, i, now])
  return out
}

export function tableReader(table) {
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

export function fontReader({ hb, font }) {
  const f = new hb.Font(new hb.Face(new hb.Blob(font)))
  const cache = new Map()
  // -> for each UTF-16 unit the number of its reading, 0 where there is none
  function numbers(text) {
    const old = text.length < 12 && cache.get(text)
    if (old) return old
    const b = new hb.Buffer()
    b.addText(text)
    b.guessSegmentProperties()
    hb.shape(f, b)
    const out = new Uint16Array(text.length)
    for (const g of b.getGlyphInfosAndPositions()) if (g.xAdvance) out[g.cluster] = g.xAdvance
    if (text.length < 12) cache.set(text, out)
    return out
  }
  const same = (text, whole, a, b) => numbers(text.slice(a, b)).every((x, i) => x === whole[a + i] || !whole[a + i])

  // -> [[start, end, number]]: the kanji to put in an element. breaks: also where a line break inside the run would change a reading
  function plan(text, { breaks = false } = {}) {
    const out = []
    if (!HAN.test(text)) return out
    const whole = numbers(text)
    for (const [a, b, kind] of runsOf(text)) {
      if (kind !== 'han') continue
      let end = b
      while (end > a && !whole[end - 1]) end-- // punctuation behind the kanji
      const cuts = []
      for (let i = a; i < end; i += text.codePointAt(i) > 0xffff ? 2 : 1) cuts.push(i)
      let fine = same(text, whole, a, b)
      if (fine && breaks) fine = cuts.slice(1).every(k => same(text, whole, a, k) && same(text, whole, k, b))
      if (fine) continue
      // from the left: the longest rest that reads well by itself stays plain
      for (let n = 0; n < cuts.length; n++) {
        const i = cuts[n]
        if (!breaks && n && same(text, whole, i, b)) break
        if (whole[i]) out.push([i, cuts[n + 1] ?? end, whole[i]])
      }
    }
    return out
  }

  return Object.assign(plan, { numbers })
}

export function createHelper(plan) {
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

  function apply(root, { family, breaks } = {}) {
    const t0 = performance.now()
    let chars = 0, marked = 0
    for (const nodes of blocks(root, family)) {
      const text = nodes.map(([n]) => n.data).join('')
      chars += text.length
      const todo = plan(text, { breaks })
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
  return { apply, undo, plan }
}
