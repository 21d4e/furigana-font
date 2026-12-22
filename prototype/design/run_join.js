// Can a page make Chromium hand a kanji and the kana after it to the font together? The test font widens 下 to 3 em when り follows,
// so 下り measures 400 px when it works and 200 px when the two are shaped apart (HarfBuzz on the whole string: 3000 + 1000 units).
// Make the font first:  python run_join_font.py base.ttf dir/t.ttf      usage: node run_join.js dir
const{chromium}=require('playwright');const fs=require('fs');(async()=>{const b=await chromium.launch();const p=await b.newPage();
fs.writeFileSync(process.argv[2]+'/t.html','<!doctype html><html lang=ja><meta charset=utf-8><style>@font-face{font-family:t;src:url(t.ttf)}*{font:100px t}</style><div id=d></div>');await p.goto('file://'+require('path').resolve(process.argv[2])+'/t.html');
console.log(JSON.stringify(await p.evaluate(async()=>{await document.fonts.load('100px t');const d=document.getElementById('d'),out={};
const m=(n,t,css,attr={})=>{const s=document.createElement('span');s.style.cssText='white-space:pre;display:inline-block;'+(css||'');for(const k in attr)s.setAttribute(k,attr[k]);s.textContent=t;d.append(s);const r=s.getBoundingClientRect();out[n]=Math.round(Math.max(r.width,r.height));s.remove()};
m('plain','下り');m('kanji only','下');
for(const[n,c]of Object.entries({optimizeLegibility:'text-rendering:optimizeLegibility',geometric:'text-rendering:geometricPrecision',vertical:'writing-mode:vertical-rl',upright:'writing-mode:vertical-rl;text-orientation:upright',sideways:'writing-mode:vertical-rl;text-orientation:sideways',locale:'font-language-override:"JAN"',spacing:'letter-spacing:0.01px',combine:'writing-mode:vertical-rl;text-combine-upright:all',isolate:'unicode-bidi:bidi-override'}))m(n,'下り',c);
for(const l of['en','und','ja-Hani','ja-Hira','ja-Jpan','zh'])m('lang '+l,'下り','',{lang:l});
for(const[n,x]of Object.entries({ZWJ:'\u200d',WJ:'\u2060',CGJ:'\u034f',VS1:'\ufe00',IVS:'\u{e0100}',longvowel:'ー'}))m('with '+n,'下'+x+'り');
const c=document.createElement('canvas').getContext('2d');c.font='100px t';out.canvas=Math.round(c.measureText('下り').width);

return out})));await b.close()})()
