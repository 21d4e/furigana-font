// More ways than run_join.js tries, with the same test font (400: shaped together, 200: apart). Only private-use characters for both letters work.
// The font also needs U+E000 -> the glyph of 下 and U+E001 -> the glyph of り in its cmap.   usage: node run_join2.js /absolute/dir   (dir holds t.ttf)
const{chromium}=require('playwright');const fs=require('fs');(async()=>{const S=process.argv[2];const b=await chromium.launch();const p=await b.newPage();
fs.writeFileSync(S+'/t.html','<!doctype html><html lang=ja><meta charset=utf-8><style>@font-face{font-family:t;src:url(t.ttf)}*{font:100px t}</style><div id=d></div>');await p.goto('file://'+S+'/t.html');
console.log(b.version(),JSON.stringify(await p.evaluate(async()=>{await document.fonts.load('100px t');const d=document.getElementById('d'),o={};
const m=(n,t,css)=>{const s=document.createElement('span');s.style.cssText='white-space:pre;display:inline-block;'+(css||'');s.textContent=t;d.append(s);o[n]=Math.round(s.getBoundingClientRect().width)};
m('plain','下り');m('both PUA','\ue000\ue001');m('kanji PUA','\ue000り');m('kana PUA','下\ue001');
for(const c of['text-transform:full-size-kana','text-transform:full-width','font-variant-east-asian:ruby','font-kerning:none','text-spacing-trim:space-all','text-autospace:no-autospace','word-break:auto-phrase','font-synthesis:none','hyphens:manual'])m(c,'下り',c);
d.insertAdjacentHTML('beforeend','<svg width=900 height=200><text y=100 id=v>下り</text></svg><math><mi id=q>下り</mi></math>');
o.svg=Math.round(v.getComputedTextLength());o.mathml=Math.round(q.getBoundingClientRect().width);
const c=document.createElement('canvas').getContext('2d');c.font='100px t';c.fontKerning='none';c.textRendering='geometricPrecision';o.canvas=Math.round(c.measureText('下り').width);return o})));await b.close()})()
